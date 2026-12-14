"""업무 중립 고정 Express 템플릿. LLM 없이 SDK 파서로 컴파일해 검증한다 (ARCHITECTURE §4 단계 7)."""

from __future__ import annotations

import re
from typing import Literal

ProgressStage = Literal["planning", "searching", "composing", "done", "failed"]

PROGRESS_LABELS: dict[ProgressStage, str] = {
    "planning": "요청 분석 중",
    "searching": "영상 검색 중",
    "composing": "결과 화면 구성 중",
    "done": "완료",
    "failed": "실패",
}

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def express_string(value: str) -> str:
    """Express 문자열 리터럴. 제어 문자는 공백으로 바꾸고 \\ 와 \" 만 이스케이프한다."""
    cleaned = _CONTROL.sub(" ", value)
    return '"' + cleaned.replace("\\", "\\\\").replace('"', '\\"') + '"'


def progress_express(surface_id: str, stage: ProgressStage, message: str, *, update: bool) -> str:
    label = express_string(PROGRESS_LABELS[stage])
    data = f"$/progress = {{stage: {label}, message: {express_string(message)}}}"
    if update:
        return "\n".join([f"surface({express_string(surface_id)}, update=true)", data])
    return "\n".join(
        [
            f"surface({express_string(surface_id)})",
            data,
            "progress_message = Text($/progress/message)",
            'progress_stage = Text($/progress/stage, variant="caption")',
            "progress_column = Column([progress_stage, progress_message])",
            "root = Card(progress_column)",
        ]
    )
