"""dynamic 전략 배치 정확도 측정 (benchmark/layout, docs/benchmark-reports).

a2ui-service를 프로파일 설정(LLM_CONFIG, A2UI_CATALOGS, AI_EGRESS_POLICY) 그대로 프로세스 안에서 띄운다.
질의 세트의 요청마다 실제 compose 경로(strategy=dynamic)를 호출하고,
최종 화면에서 배치를 뽑아 기대 배치와 비교한다.
전체 A2UI 생성(baseline)과는 다른 실험이다: 모델은 블록 배치(JSON)만 고르고 화면은 서버가 조립한다.

사용: scripts/bench-layout.sh <profile> [--repeat N]
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from a2ui_service.main import create_app, load_from_env
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BLOCKS = {"VideoPlayer": "player", "VideoResultList": "list", "VideoScoreChart": "chart"}
# 결과 5건: 배치 판단에는 결과 내용이 쓰이지 않지만 화면 조립·검증 경로는 실제와 같게 한다.
RESULTS = [
    {
        "matchRef": f"mr_{i:032x}",
        "title": f"영상 {i + 1:02d}",
        "startSec": 25.0 * i,
        "endSec": 25.0 * i + 30,
        "score": round(0.42 - 0.02 * i, 2),
        "rank": i + 1,
    }
    for i in range(5)
]
CAPABILITIES = {
    "1.0": {
        "supportedCatalogIds": [
            "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
            "https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json",
        ]
    }
}


def layout_of(messages: list[dict[str, Any]]) -> list[list[str]]:
    """createSurface의 root 아래에서 결과 블록만 행 단위로 뽑는다(제목·재검색 줄 제외)."""
    surface = messages[0]["createSurface"]
    nodes = {n["id"]: n for n in surface["components"]}
    rows: list[list[str]] = []
    for child in nodes["root"]["children"]:
        node = nodes[child]
        if node["component"] == "Row":
            row = [BLOCKS[nodes[c]["component"]] for c in node["children"] if nodes[c]["component"] in BLOCKS]
            if row:
                rows.append(row)
        elif node["component"] in BLOCKS:
            rows.append([BLOCKS[node["component"]]])
    return rows


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()  # noqa: S603, S607


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", default=str(ROOT / "benchmark/layout/uc01-layout-requests.v1.yaml"))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--max-attempts", type=int, default=2)
    args = parser.parse_args()
    dataset = yaml.safe_load(Path(args.set).read_text(encoding="utf-8"))

    out = ROOT / "benchmark/results" / f"layout-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    out.mkdir(parents=True)
    rows: list[dict[str, Any]] = []
    with TestClient(create_app(load_from_env)) as client:
        info = client.get("/v1/info").json()
        manifest = {
            "experiment": "uc01-dynamic-layout",
            "dataset": {"path": str(Path(args.set).relative_to(ROOT)), "version": dataset["version"]},
            "git": {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))},
            "host": {"machine": platform.machine(), "system": platform.platform()},
            "a2uiService": info,
            "strategy": "dynamic",
            "maxAttempts": args.max_attempts,
            "repeat": args.repeat,
            "startedAt": datetime.now(UTC).isoformat(),
        }
        for rep in range(1, args.repeat + 1):
            for req in dataset["requests"]:
                body = {
                    "surfaceId": "result-bench",
                    "task": "video.search.v1",
                    "query": "벤치마크",
                    "results": RESULTS,
                    "priorMessages": [],
                    "rendererCapabilities": CAPABILITIES,
                    "options": {
                        "format": "express",
                        "maxAttempts": args.max_attempts,
                        "strategy": "dynamic",
                        "requestText": req["text"],
                    },
                }
                started = time.perf_counter()
                response = client.post("/v1/surfaces/compose", json=body)
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                response.raise_for_status()
                data = response.json()
                actual = layout_of(data["messages"])
                row = {
                    "repeat": rep,
                    "id": req["id"],
                    "category": req["category"],
                    "text": req["text"],
                    "accept": req["accept"],
                    "actual": actual,
                    "correct": actual in req["accept"],
                    "fallbackUsed": data["fallbackUsed"],
                    "elapsedMs": elapsed_ms,
                    "diagnostics": data["diagnostics"],
                }
                rows.append(row)
                mark = "O" if row["correct"] else "X"
                fb = int(data["fallbackUsed"])
                print(f"[{rep}] {req['id']:3} {mark} fb={fb} {elapsed_ms:5d}ms {actual}")
        manifest["finishedAt"] = datetime.now(UTC).isoformat()
    (out / "run-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"\n결과: {out}")
    total = len(rows)
    correct = sum(r["correct"] for r in rows)
    fallback = sum(r["fallbackUsed"] for r in rows)
    print(f"전체 정확도 {correct}/{total}, fallback {fallback}/{total}")
    for cat in dict.fromkeys(r["category"] for r in rows):
        sel = [r for r in rows if r["category"] == cat]
        print(f"  {cat:11} {sum(r['correct'] for r in sel)}/{len(sel)}")
    lat = sorted(r["elapsedMs"] for r in rows)
    p95 = lat[min(len(lat) - 1, round(0.95 * (len(lat) - 1)))]
    print(f"지연 P50 {statistics.median(lat):.0f} ms, P95 {p95} ms, 최대 {lat[-1]} ms")
    if args.repeat > 1:
        by_id: dict[str, set[str]] = {}
        for r in rows:
            by_id.setdefault(r["id"], set()).add(json.dumps(r["actual"]))
        print(f"반복 간 배치가 달라진 요청: {sorted(k for k, v in by_id.items() if len(v) > 1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
