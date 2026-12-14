"""A2UI Agent SDK 사용 지점 (CLAUDE.md §4). 파싱·컴파일·검증은 SDK에 맡기고 재구현하지 않는다."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any

from a2ui.core import Catalog
from a2ui.core.basic_catalog import BasicCatalog
from a2ui.core.exceptions import A2uiCatalogError, A2uiError

# a2ui-agent-sdk 0.14.1은 namespace package 루트(a2ui/py.typed)에만 py.typed를 둬서 pyright가 하위 모듈을
# stub 없음으로 본다. 소스에는 타입이 있으므로 이 세 줄만 예외로 둔다 (docs/references 기록).
from a2ui.parser import A2uiPart, to_message_dicts  # pyright: ignore[reportMissingTypeStubs]
from a2ui.processor import (  # pyright: ignore[reportMissingTypeStubs]
    A2uiGenerator,
    A2uiRequestProcessor,
    CatalogConfig,
)
from a2ui.utils import RendererState  # pyright: ignore[reportMissingTypeStubs]

from a2ui_service.domain.compose import Message, UiCompileError

PROTOCOL_VERSION = "1.0"


class CapabilityError(ValueError):
    """렌더러 capabilities로 catalog를 협상할 수 없다."""


class SdkUiCompiler:
    """요청 하나에 묶인 컴파일러. compile 호출마다 priorMessages로 상태를 새로 만든다(무상태 서비스)."""

    def __init__(self, processor: A2uiRequestProcessor, prior_messages: Sequence[Mapping[str, Any]]) -> None:
        self._processor = processor
        self._prior = [dict(m) for m in prior_messages]

    @property
    def prompt_snippet(self) -> str:
        return self._processor.prompt_snippet

    def _state(self) -> RendererState:
        state = self._processor.create_state()
        if self._prior:
            try:
                state.commit(self._prior)
            except A2uiError as exc:
                raise UiCompileError(f"priorMessages가 유효하지 않다: {exc}") from exc
        return state

    def compile(self, text: str, *, wrapped: bool) -> list[Message]:
        state = self._state()
        try:
            parts = self._processor.parse_response(text, wrapped, state=state)
        except A2uiError as exc:
            raise UiCompileError(str(exc)) from exc
        messages: list[Message] = []
        for part in parts:
            if isinstance(part, A2uiPart):
                messages.extend(to_message_dicts(part.a2ui))
        return messages


class A2uiToolkit:
    def __init__(self, catalog_files: Sequence[Path]) -> None:
        if not catalog_files:
            raise ValueError("custom catalog 파일이 하나 이상 필요하다.")
        self.catalogs = [BasicCatalog(PROTOCOL_VERSION)] + [
            Catalog.from_json(json.loads(p.read_text(encoding="utf-8"))) for p in catalog_files
        ]
        self._generator = A2uiGenerator(catalogs=[CatalogConfig(catalog=c) for c in self.catalogs])

    def catalog_summaries(self) -> list[dict[str, str]]:
        return [{"catalogId": c.catalog_id, "protocolVersion": PROTOCOL_VERSION} for c in self.catalogs]

    def _processor(self, capabilities: Mapping[str, Any]) -> A2uiRequestProcessor:
        try:
            return self._generator.create_processor(dict(capabilities))  # pyright: ignore[reportArgumentType]
        except A2uiError as exc:
            raise CapabilityError(str(exc)) from exc

    def compiler(
        self, capabilities: Mapping[str, Any], prior_messages: Sequence[Mapping[str, Any]]
    ) -> SdkUiCompiler:
        return SdkUiCompiler(self._processor(capabilities), prior_messages)

    def validate(
        self,
        capabilities: Mapping[str, Any],
        messages: Sequence[Mapping[str, Any]],
        prior_messages: Sequence[Mapping[str, Any]],
    ) -> list[str]:
        """메시지를 priorMessages가 적용된 렌더러 상태 기준으로 검증한다. 오류 목록(빈 목록=유효)."""
        state = self._processor(capabilities).create_state()
        try:
            if prior_messages:
                state.commit([dict(m) for m in prior_messages])
        except A2uiError as exc:
            return [f"priorMessages: {exc}"]
        try:
            state.commit([dict(m) for m in messages])
        except (A2uiError, A2uiCatalogError) as exc:
            return [str(exc)]
        return []

    @staticmethod
    def sdk_versions() -> dict[str, str]:
        return {name: version(name) for name in ("a2ui-agent-sdk", "a2ui-core")}
