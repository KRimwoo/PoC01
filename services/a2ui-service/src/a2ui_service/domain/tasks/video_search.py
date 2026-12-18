"""영상 검색 업무(video.search.v1) 정의. 영상 특화 요소는 이 모듈에만 둔다 (ARCHITECTURE §3).

- 결과 항목 모델 (Harness가 정규화한 최소 정보, 파일 경로 없음)
- 결과 화면 생성 지시문과 사용자 프롬프트
- 결과 화면 Fallback 템플릿 (Mock LLM 정상 응답과 같은 구조)
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from a2ui_service.domain.prompts import tagged
from a2ui_service.domain.tasks.video_components import CATALOG
from a2ui_service.domain.templates import express_string

TASK_ID = "video.search.v1"
REFINE_ACTION = "video.search.refine"
SEARCH_RESULTS_TAG = "search_results"
SURFACE_ID_TAG = "surface_id"
QUERY_TAG = "query"


METRICS = ("peakAltitudeM", "deltaAltitudeM", "rotationDps", "jitterDps")


@dataclass(frozen=True)
class ResultItem:
    match_ref: str
    title: str
    start_sec: float
    end_sec: float
    score: float | None
    rank: int
    evidence: str | None = None
    metrics: dict[str, float] = field(default_factory=dict[str, float])

    def to_wire(self) -> dict[str, object]:
        return {
            "matchRef": self.match_ref,
            "title": self.title,
            "startSec": self.start_sec,
            "endSec": self.end_sec,
            **({"score": self.score} if self.score is not None else {"evidence": self.evidence}),
            "rank": self.rank,
            **self.metrics,
        }


COMPOSE_INSTRUCTIONS = (
    "You build the result screen for a video search.\n"
    "Create exactly one new surface with the given surface id. Use only the provided results;\n"
    "never invent matchRef values. Put the results array in the data model at /results,\n"
    "show them with VideoResultList bound to /results and /selection, and show a VideoPlayer bound to\n"
    "/selection. Initialize /selection with the first result's {matchRef, startSec, endSec}.\n"
    "Place the VideoResultList and the VideoPlayer side by side in one Row (list first).\n"
    "Add a TextField bound to /refine/query (initialized with the query) and a Button whose action is\n"
    f'Event("{REFINE_ACTION}", {{query: $/refine/query}}).\n'
    "If there are no results, show a short message and the refine controls only."
)


def compose_user_prompt(surface_id: str, query: str, results: Sequence[ResultItem]) -> str:
    payload = [r.to_wire() for r in results]
    return "\n".join(
        [
            tagged(SURFACE_ID_TAG, surface_id),
            tagged(QUERY_TAG, query),
            tagged(SEARCH_RESULTS_TAG, json.dumps(payload, ensure_ascii=False)),
        ]
    )


def _number(value: float | int) -> str:
    return json.dumps(value)


def _result_map(r: ResultItem) -> str:
    metrics = "".join(f", {k}: {_number(r.metrics[k])}" for k in METRICS if k in r.metrics)
    basis = (
        f"score: {_number(r.score)}"
        if r.score is not None
        else f"evidence: {express_string(r.evidence or '')}"
    )
    return (
        f"{{matchRef: {express_string(r.match_ref)}, title: {express_string(r.title)}, "
        f"startSec: {_number(r.start_sec)}, endSec: {_number(r.end_sec)}, "
        f"{basis}, rank: {r.rank}{metrics}}}"
    )


def result_express(
    surface_id: str,
    query: str,
    results: Sequence[ResultItem],
    *,
    rows: Sequence[Sequence[str]] | None = None,
) -> str:
    lines = [f"surface({express_string(surface_id)})", f"$/refine = {{query: {express_string(query)}}}"]
    if results:
        first = results[0]
        lines += [
            "$/results = [" + ", ".join(_result_map(r) for r in results) + "]",
            f"$/selection = {{matchRef: {express_string(first.match_ref)}, "
            f"startSec: {_number(first.start_sec)}, endSec: {_number(first.end_sec)}}}",
            f"title = Text({express_string(f'검색 결과 {len(results)}건')})",
        ]
        body = ["title"]
        for index, row in enumerate(rows if rows is not None else [["list", "player"]]):
            children: list[str] = []
            for block in row:
                component = CATALOG[block]
                lines.append(component.express())
                children.append(component.node_id)
            if len(children) == 1:
                body.append(children[0])
            else:
                name = f"row_{index}" if rows else "result_row"
                lines.append(f"{name} = Row([{', '.join(children)}])")
                body.append(name)
    else:
        lines.append(
            f"title = Text({express_string('검색 결과가 없습니다. 검색어를 바꿔 다시 검색하세요.')})"
        )
        body = ["title"]
    lines += [
        f"refine_field = TextField({express_string('검색어 수정')}, $/refine/query)",
        f"refine_label = Text({express_string('다시 검색')})",
        f'refine_button = Button(refine_label, action=Event("{REFINE_ACTION}", {{query: $/refine/query}}))',
        "refine_row = Row([refine_field, refine_button])",
        "root = Column([" + ", ".join([*body, "refine_row"]) + "])",
    ]
    return "\n".join(lines)
