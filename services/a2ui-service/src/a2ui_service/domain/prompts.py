"""프롬프트 공통 도구와 의도 추론 프롬프트. 태그 형식은 Mock LLM과 공유하는 계약이다."""

from __future__ import annotations

from collections.abc import Sequence

USER_REQUEST_TAG = "user_request"
ALLOWED_WORKFLOWS_PREFIX = "Allowed workflows: "


def tagged(tag: str, content: str) -> str:
    return f"<{tag}>\n{content}\n</{tag}>"


def extract_tagged(text: str, tag: str) -> str | None:
    start, end = f"<{tag}>\n", f"\n</{tag}>"
    i = text.find(start)
    if i < 0:
        return None
    j = text.find(end, i + len(start))
    return None if j < 0 else text[i + len(start) : j]


INTENT_SYSTEM = (
    "You convert a user's request into a JSON object that matches the given schema.\n"
    "Return only JSON. Choose workflow from the allowed list.\n"
    "query: a concise search phrase describing what the user wants to find, in the user's language.\n"
    "Exclude UI instructions (layout, charts, player size, positions) from the search phrase.\n"
    "route: choose previous for a reference to earlier results, rank selection or extending playback; "
    "telemetry for altitude, climb, descent or missing flight data alone; combined for a visible subject "
    "plus telemetry; otherwise visual. A climb or descent is telemetry even without the word altitude.\n"
    "scene: ONLY for a visual subject combined with flight altitude or missing vehicle records, "
    "copy the exact visual subject phrase from the request. Otherwise return an empty string. "
    "Never include altitude, ranking or telemetry in scene. Keep the full meaning in query.\n"
    'If the user only asks about flight records, altitude or change, set "scene": "".\n'
    "topK: how many results to show (use 5 when the user does not say)."
)


def intent_user_prompt(text: str, allowed_workflows: Sequence[str]) -> str:
    return "\n".join(
        [ALLOWED_WORKFLOWS_PREFIX + ", ".join(allowed_workflows), tagged(USER_REQUEST_TAG, text)]
    )
