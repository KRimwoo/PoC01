"""의도 추론 결과 스키마. LLM 출력은 이 스키마로 런타임 검증한다."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    route: Literal["visual", "telemetry", "combined", "previous"] = "visual"
    scene: Annotated[str, Field(max_length=500)] = ""
    workflow: str
    query: Annotated[str, Field(min_length=1, max_length=500)]
    topK: Annotated[int, Field(ge=1, le=50)]  # noqa: N815 (계약 필드)


def intent_json_schema(allowed_workflows: Sequence[str]) -> dict[str, object]:
    """structured output용 JSON Schema. workflow는 허용 목록 enum으로 제한한다."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["workflow", "query", "topK", "scene", "route"],
        "properties": {
            "route": {"type": "string", "enum": ["visual", "telemetry", "combined", "previous"]},
            "scene": {"type": "string", "maxLength": 500},
            "workflow": {"type": "string", "enum": list(allowed_workflows)},
            "query": {"type": "string", "minLength": 1, "maxLength": 500},
            "topK": {"type": "integer", "minimum": 1, "maximum": 50},
        },
    }
