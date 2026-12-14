"""config/models/<profile>.yaml의 모델을 내려받는다 (DEPLOYMENT §7.5).

- Hugging Face: 고정 revision만 받는다. 이미 있으면 건너뛴다(huggingface_hub이 파일 단위로 확인).
- Ollama: 임시로 `ollama serve`(OLLAMA_NO_CLOUD=1, 지정한 OLLAMA_MODELS)를 띄워 pull한 뒤 종료한다.
  같은 주소에 서버가 이미 있으면 실패한다. 받은 모델의 ID가 설정의 digest와 다르면 실패한다.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import yaml


def fetch_hf(entries: list[dict[str, Any]]) -> None:
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import snapshot_download  # pyright: ignore[reportUnknownVariableType]

    for e in entries:
        dest = Path(e["dest"]).expanduser()
        print(f"HF   {e['repo']}@{e['revision'][:12]} -> {dest}")
        snapshot_download(e["repo"], revision=e["revision"], local_dir=dest)


def _up(host: str) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}/api/version", timeout=2):
            return True
    except OSError:
        return False


def fetch_ollama(conf: dict[str, Any]) -> None:
    binary = shutil.which("ollama")
    if binary is None:
        raise SystemExit("ollama가 없다 (brew install ollama).")
    host = conf["host"]
    if _up(host):
        raise SystemExit(f"{host}에 이미 Ollama 서버가 있다. 종료 후 다시 실행한다.")
    models_dir = Path(conf["modelsDir"]).expanduser()
    models_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "OLLAMA_HOST": host, "OLLAMA_MODELS": str(models_dir), "OLLAMA_NO_CLOUD": "1"}
    quiet = subprocess.DEVNULL
    server = subprocess.Popen([binary, "serve"], env=env, stdout=quiet, stderr=quiet)  # noqa: S603
    try:
        deadline = time.monotonic() + 30
        while not _up(host):
            if time.monotonic() > deadline or server.poll() is not None:
                raise SystemExit("임시 ollama serve가 준비되지 않았다.")
            time.sleep(0.3)
        for m in conf["models"]:
            print(f"OLLAMA {m['name']}")
            subprocess.run([binary, "pull", m["name"]], env=env, check=True)  # noqa: S603
            listed = subprocess.run(  # noqa: S603
                [binary, "list"], env=env, check=True, capture_output=True, text=True
            ).stdout
            row = next((r.split() for r in listed.splitlines()[1:] if r.split()[:1] == [m["name"]]), None)
            if row is None or row[1] != m["digest"]:
                raise SystemExit(f"{m['name']} ID 불일치: {row[1] if row else '없음'} != {m['digest']}")
    finally:
        server.terminate()
        server.wait(timeout=10)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("profile")
    args = parser.parse_args()
    conf = yaml.safe_load((root / "config" / "models" / f"{args.profile}.yaml").read_text(encoding="utf-8"))
    fetch_hf(conf.get("huggingface") or [])
    if conf.get("ollama"):
        fetch_ollama(conf["ollama"])
    print("완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
