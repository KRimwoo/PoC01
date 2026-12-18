"""UC01 presentation intent inferred from the task and actual result statistics."""

import json
import re
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from a2ui_service.domain.compose import UiCompileError
from a2ui_service.domain.tasks.video_components import plan_rows
from a2ui_service.domain.tasks.video_search import METRICS, ResultItem, result_express


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Literal["review", "inspect", "compare_scores"]


INSTRUCTIONS = """Choose the user's task from the request and available candidates. Return JSON.
review: browse multiple scenes, survey an entire set, find all occurrences or compare scenes visually.
inspect: locate a particular subject, a best match or inspect one scene closely. Default for a simple search.
compare_scores: explicitly compare numerical similarities or rankings.
Do not infer safety, quality, fault or completeness from similarity scores.
여러 장면을 훑거나 모두 찾는 목적은 review, 특정 대상을 자세히 보려면 inspect,
검색 점수 자체를 비교할 때만 compare_scores를 선택한다."""


def prompt(request: str, query: str, results: Sequence[ResultItem]) -> str:
    scores = [r.score for r in results if r.score is not None]
    return json.dumps(
        {
            "request": request,
            "query": query,
            "candidateCount": len(results),
            "distinctTitles": len({r.title for r in results}),
            "scoreRange": [min(scores), max(scores)] if scores else None,
            "measurementCounts": {k: sum(k in r.metrics for r in results) for k in METRICS},
            "segmentsSec": [[r.start_sec, r.end_sec] for r in results],
        },
        ensure_ascii=False,
    )


def to_express(
    text: str, surface_id: str, query: str, results: Sequence[ResultItem], request: str = ""
) -> str:
    try:
        purpose = Plan.model_validate_json(text).purpose
    except ValidationError as exc:
        raise UiCompileError("invalid presentation purpose") from exc
    # Scope and quantitative comparison are independent. Explicit wording overrides model defaults.
    all_scenes = re.search(r"모두|모든|전부|전체|한눈에|여러 (장면|구간|사례)|빠짐없이", request)
    detail = re.search(r"(가장|제일) (잘|선명|뚜렷)|하나만|한 (장면|구간)만|자세히", request)
    scores = re.search(r"(점수|유사도|순위).{0,14}(비교|차이|분포|그래프|차트)", request)
    exclude = re.search(r"(점수|유사도|순위).{0,10}(없이|제외|빼고|말고|비교하지|보여주지)", request)
    rows = plan_rows(
        count=len(results),
        comparable=any(sum(k in r.metrics for r in results) >= 2 for k in METRICS),
        scored=all(r.score is not None for r in results),
        overview=bool(all_scenes) or (purpose == "review" and not detail and not scores),
        compare=not exclude and (bool(scores) or purpose == "compare_scores"),
    )
    return result_express(surface_id, query, results, rows=rows)
