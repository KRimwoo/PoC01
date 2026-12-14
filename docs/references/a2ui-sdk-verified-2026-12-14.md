# A2UI SDK 확인 사항 (단계 2 구현 중 확인)

확인일 2026-12-14. 설치 패키지와 그 소스를 직접 읽거나 테스트로 확인했다. 버전이 바뀌면 다시 확인한다.

| 패키지 | 버전 |
|---|---|
| `a2ui-agent-sdk` (Python) | 0.14.1 (`services/a2ui-service/uv.lock`) |
| `a2ui-core` (Python, SDK 의존) | 0.9.0 |
| `@a2ui/web_core` | 0.18.0 |
| `@a2ui/react` | 0.17.1 |

## Python (`a2ui-agent-sdk`)
- 생성: `A2uiGenerator(catalogs=[CatalogConfig(catalog=BasicCatalog("1.0")), CatalogConfig(catalog=Catalog.from_json(...))])` → `create_processor(renderer_capabilities)`. capabilities가 None이면 `A2uiCatalogError`.
- 프롬프트용 catalog 설명: `processor.prompt_snippet`.
- 파싱: `parse_response(text, wrapped, state=RendererState)` → `A2uiPart`/`TextPart`. 메시지 dict 변환은 `to_message_dicts(part.a2ui)`.
- 오류는 `A2uiError` 하위 예외로 온다: `A2uiCompilationParseError`, `A2uiCompilationValidationError`, `A2uiValidationError`, `A2uiCatalogError`.
- update(`surface("id", update=true)`) 컴파일은 같은 Surface의 상태가 `RendererState`에 있어야 한다. 없으면 "Surface not found". → `processor.create_state(); state.commit(prior_messages)`로 다시 만든다 (ADR-008 §3).
- 여러 catalog를 쓰면 컴포넌트마다 `@catalogId`가 붙는다.
- v1.0 renderer capabilities 키는 `"1.0"`(`a2ui/core/schema/v1_0/constants.py`의 `PROTOCOL_VERSION`).
- 패키징: `py.typed`가 namespace 패키지 루트(`a2ui/`)에만 있어서 pyright strict가 `a2ui.parser`, `a2ui.processor`, `a2ui.utils` import에 `reportMissingTypeStubs`를 낸다. 해당 import 3곳에만 줄 단위 ignore를 두었다 (`adapters/a2ui_sdk.py`).

## Express DSL (컴파일로 확인한 문법)
- `surface("id")`, `surface("id", update=true)`
- `$/path = 값` → dataModel 초기값
- 컴포넌트는 위치 인자: `Text("...")`, `Column([a, b])`, `Row([...])`, `TextField("라벨", $/path)`, `Button(child, action=Event("name", {k: $/path}))`
- 커스텀 catalog(v1.0)는 `common_types.json#/$defs/DynamicValue`를 참조하고 `$defs.anyComponent`, `anyFunction`을 선언해야 컴파일된다.

## TypeScript (`@a2ui/web_core`, `@a2ui/react`)
- `new MessageProcessor<ReactCatalogComponent>([basicCatalog, customCatalog], onAction)`.
- `getRendererCapabilities({ versions: ['1.0'] })` → `{"1.0": {supportedCatalogIds: [...]}}`. **v1.0 버전 문자열에는 `v`가 없다**(`ProtocolVersion = 'v0.8' | 'v0.9' | 'v0.9.1' | '1.0' | (string & {})`). 타입이 임의 문자열을 허용하므로 `'v1.0'`도 컴파일되지만 Python SDK가 인식하지 못한다. 단위 테스트(`src/a2ui/session.test.ts`)로 고정했다.
- 커스텀 컴포넌트: `createComponentImplementation({ name, schema: z.object({...}) }, ({ props }) => ...)`, 등록은 `new Catalog(id, '1.0', [...])`.
  - `DynamicValueSchema` 등은 `@a2ui/web_core/v1_0`에서 가져온다.
  - 동적 prop마다 setter(`setSelection` 등)가 생겨 양방향 바인딩이 된다. action prop은 호출 가능한 함수가 된다.
- `processMessagesWithErrors(unknown)`은 오류를 던지지 않고 목록으로 돌려준다.
- `ActionPayload`: `{name, surfaceId, sourceComponentId, timestamp, context, catalogId?}`.
