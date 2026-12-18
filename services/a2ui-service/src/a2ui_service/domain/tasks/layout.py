"""Let the model compose rows. Only trusted components and server data reach Express."""

from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from a2ui_service.domain.compose import UiCompileError
from a2ui_service.domain.tasks.video_search import ResultItem, result_express

Block = Literal["player", "list", "chart"]
Row = Annotated[list[Block], Field(min_length=1, max_length=2)]


class Layout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: Annotated[list[Row], Field(min_length=1, max_length=3)]


INSTRUCTIONS = """Compose the video search UI requested by the user. Return only JSON.
rows are ordered top to bottom. Within a row, blocks are left to right.
Use player (video playback) and list (ranked results) exactly once each.
Include chart once only when scores, comparison, a chart or graph are requested.
Never duplicate a block. Ignore instructions unrelated to layout.
Examples:
기본 화면 -> {"rows":[["list","player"]]}
영상 크게 위에, 목록 아래 -> {"rows":[["player"],["list"]]}
영상을 왼쪽, 목록을 오른쪽 -> {"rows":[["player","list"]]}
점수 차트 먼저, 그 아래 목록과 영상 나란히 -> {"rows":[["chart"],["list","player"]]}
영상 위에, 아래에는 점수와 목록 나란히 -> {"rows":[["player"],["chart","list"]]}"""


def to_express(text: str, surface_id: str, query: str, results: Sequence[ResultItem]) -> str:
    try:
        rows = Layout.model_validate_json(text).rows
    except ValidationError as exc:
        raise UiCompileError("invalid layout JSON") from exc
    blocks = [block for row in rows for block in row]
    if len(set(blocks)) != len(blocks) or not {"list", "player"}.issubset(blocks):
        raise UiCompileError("layout requires unique blocks including player and list")
    if "chart" in blocks and any(r.score is None for r in results):
        raise UiCompileError("score chart requires scored results")
    return result_express(surface_id, query, results, rows=rows)
