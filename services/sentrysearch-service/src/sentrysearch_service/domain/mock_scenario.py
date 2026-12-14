"""Mock 시나리오 (CONTRACTS §3.1). provider=mock에서만 의미가 있다."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

ScenarioKind = Literal["normal", "empty", "slow", "error", "timeout", "malformed"]

_PATTERN = re.compile(r"^(normal|empty|timeout|malformed|slow:(\d{1,6})|error:([45]\d\d))$")


_SIMPLE: dict[str, ScenarioKind] = {
    "normal": "normal",
    "empty": "empty",
    "timeout": "timeout",
    "malformed": "malformed",
}


class InvalidScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class MockScenario:
    kind: ScenarioKind
    delay_ms: int = 0
    status: int = 0

    @classmethod
    def parse(cls, raw: str) -> MockScenario:
        match = _PATTERN.fullmatch(raw.strip())
        if match is None:
            raise InvalidScenarioError(f"알 수 없는 X-Mock-Scenario: {raw!r}")
        token = match.group(1)
        if token.startswith("slow:"):
            return cls(kind="slow", delay_ms=int(match.group(2)))
        if token.startswith("error:"):
            return cls(kind="error", status=int(match.group(3)))
        return cls(kind=_SIMPLE[token])
