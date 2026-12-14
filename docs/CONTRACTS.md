# CONTRACTS

이 문서는 계약의 설명서다. 기계 판독 가능한 단일 원천은 `contracts/` 디렉터리이며, 둘이 다르면 `contracts/`가 우선한다.

- `contracts/harness.openapi.json`, `contracts/a2ui-service.openapi.json`, `contracts/sentrysearch-service.openapi.json`: 구현에서 생성하고 테스트가 드리프트를 검사한다. 갱신: `scripts/export-contracts.sh`.
- 상태: 단계 2(2026-12-14)에 UC01 범위를 구현으로 확정했다. [후보]로 표시한 항목은 아직 구현하지 않았다.

공통 규칙
- JSON, UTF-8, 필드명 camelCase. 시간은 초 단위 실수(`*Sec`) 또는 RFC 3339 UTC.
- 모든 외부 입력은 수신 측에서 런타임 스키마 검증.
- 오류 응답은 RFC 9457 Problem Details: `{type, title, status, detail, code, traceId}`. 요청 본문의 알 수 없는 필드, 필수 필드 누락, 형식 오류는 400 `INVALID_REQUEST`다(FastAPI의 기본 422는 쓰지 않는다).
- 버전: URL 경로 `/v1`. 파괴적 변경 시 `/v2` 추가.

## 1. Renderer ↔ Harness

### 1.1 REST
| Method | Path | 설명 |
|---|---|---|
| POST | `/api/sessions` | 세션 생성 → `{sessionId}` |
| POST | `/api/generations` | `{sessionId, text, rendererCapabilities, scenarios?}` → 202 `{generationId, eventsUrl}`. 같은 세션의 진행 중 Generation은 취소된다(세션당 활성 1개) |
| GET | `/api/generations/{id}/events` | SSE 스트림 (`Last-Event-ID` 지원) |
| POST | `/api/generations/{id}/cancel` | 취소 → 202, 이미 종료됨 → 409 `ALREADY_FINISHED` |
| POST | `/api/actions` | `{sessionId, surfaceId, action: {name, surfaceId, sourceComponentId?, timestamp?, context?}, dataModel?}` → 202 `{generationId, eventsUrl}` (새 Generation이 없으면 둘 다 null) |
| GET | `/api/media/{matchRef}/sources` | 재생 후보 `{durationSec, sources: [{url, type}]}` (ADR-009). `url`은 `/api/media/{matchRef}/{index}`, `type`은 codecs 포함 MIME. 미발급·만료·형식 오류 참조는 404 |
| GET | `/api/media/{matchRef}/{index}` | 후보 영상 바이트, HTTP Range 지원(206). 범위 밖 index는 404 |
| GET | `/api/debug/generations/{id}` | Debug Inspector용: 상태·intent·진단·이벤트. `Harness:EnableDebugEndpoints=true`일 때만, 아니면 404 |
| GET | `/api/info` | 프로파일, 기동 시 확인한 두 서비스의 `/v1/info` |
| GET | `/health/live`, `/health/ready` | ready는 기동 가드(ServiceGuard) 통과 후 200 |

- `rendererCapabilities`: A2UI v1.0 형식 `{"1.0": {supportedCatalogIds: [...]}}`. 키는 `"1.0"`이다(`"v1.0"` 아님). Harness는 형식만 보고, catalog 협상은 a2ui-service의 SDK가 한다.
- `scenarios`: `{search?, llm?}` Mock 시나리오(§3.1, §2.1). `mock` 프로파일에서만 허용하고 다른 프로파일에서는 400.
- `text`: 공백 제외 1자 이상, 최대 `Generation:MaxRequestLength`(기본 설정 2000)자.
- `matchRef`: `mr_` + 소문자 hex 32자(128비트 난수). Generation마다 결과 구간별로 새로 발급하고 `VideoWorkflow:MatchRefTtl` 뒤 만료된다.

### 1.2 SSE 이벤트
`id: {generationId}:{seq}` (seq는 Generation 내 1부터 단조 증가), `event:` 아래 이름, `data:` JSON.

| event | data | 비고 |
|---|---|---|
| `generation.started` | `{generationId, state}` | |
| `generation.state` | `{generationId, state, detail?}` | `planning/searching/composing` |
| `a2ui.messages` | `{generationId, surfaceId, messages: A2UI v1.0 Agent→Renderer 메시지 배열}` | 검증 완료된 메시지만 |
| `generation.completed` | `{generationId, summary: {resultCount, fallbackUsed}}` | 종료 이벤트 |
| `generation.failed` | `{generationId, code, message}` | 종료 이벤트 |
| `generation.cancelled` | `{generationId}` | 종료 이벤트 |
| (주석 행) | — | 15초 간격 `: heartbeat` SSE 주석. 이벤트가 아니므로 seq를 쓰지 않는다 |

규칙: 종료 이벤트 이후 해당 Generation 이벤트 없음. 재연결 시 Harness는 `seq > lastSeq` 이벤트를 저장소에서 재전송.

Surface 규칙
- Progress Surface `progress-{generationId}`: Generation 시작 직후 생성하고, 단계가 바뀔 때 `updateDataModel`로 갱신한다(`/progress/stage`, `/progress/message`). 실패하면 `failed` 단계로 갱신한다. 완료 후에도 삭제하지 않는다.
- 결과 Surface `result-{generationId}`: 검증을 통과한 메시지만 보낸다.
- Renderer는 현재 Generation의 Surface만 표시한다.

실패 코드 (`generation.failed.code`): `INTENT_FAILED`, `INTENT_REJECTED`(허용 목록 밖 workflow, 범위 밖 query/topK), `SEARCH_FAILED`, `SEARCH_RESPONSE_INVALID`(계약 위반, 안전하지 않은 sourceRef, startSec > endSec 등), `COMPOSE_FAILED`, `UI_REFERENCE_INVALID`, `MEDIA_NOT_PREPARED`(검색된 영상이 수집 manifest에 없음, ADR-009), `INTERNAL_ERROR`.

## 2. Harness ↔ a2ui-service (`contracts/a2ui-service.openapi.json`)
서비스는 무상태. 필요한 문맥은 요청에 모두 포함.

| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/v1/intent` | `{text, allowedWorkflows[], locale}` | `{intent: {workflow, query, sort?, filters?, topK}, diagnostics}` |
| POST | `/v1/surfaces/progress` | `{surfaceId, stage, message, rendererCapabilities, priorMessages[]}` | `{messages[]}`. priorMessages가 비어 있으면 `createSurface`, 있으면 `updateDataModel` |
| POST | `/v1/surfaces/compose` | `{surfaceId, task: "video.search.v1", query, results[], priorMessages[], rendererCapabilities, options: {format: "express", maxAttempts: 1..5, strategy: "baseline"\|"fallback_only"}}` | `{messages[], fallbackUsed, diagnostics}` |
| POST | `/v1/validate` | `{messages[], priorMessages[], rendererCapabilities}` | `{valid, errors[]}` |
| GET | `/v1/catalogs` | — | `{catalogs: [{catalogId, protocolVersion}]}` |
| GET | `/health/live`, `/health/ready` | — | — |
| GET | `/v1/info` | — | `{llm: {provider, serverMode, baseUrlHost, model, serverVersion, modelFingerprint, structuredOutputMode, sampling}, egressPolicy, sdkVersions, validatedAt}` (비밀값 제외, ADR-006) |

`diagnostics`: `{attempts, inputTokens, outputTokens, llmLatencyMs[], validationErrors[], repairActions[], strategy, fallbackReason}` — 벤치마크 지표의 원천. 측정 불가 값은 null(추정 금지). 한 번이라도 토큰 수를 모르면 합계도 null.

compose 처리 (ADR-008)
- `baseline`: LLM이 Express를 생성 → SDK 컴파일·검증 → 실패하면 `maxAttempts`까지 단순 재시도(오류 피드백 없음).
- 끝까지 실패하거나 LLM 오류가 나면 고정 Express 템플릿을 같은 SDK로 컴파일한 Fallback UI를 돌려준다. 이때 `fallbackUsed=true`, `fallbackReason`에 원인이 들어간다.
- `fallback_only`: LLM을 호출하지 않고 Fallback UI만 만든다. Harness는 생성 UI에 이번 Generation에서 발급하지 않은 matchRef가 있을 때 이 전략으로 다시 요청한다(UC01-R4).
- 오류 코드: `NOT_READY`(503), `INVALID_REQUEST`(400), `CAPABILITY_MISMATCH`(400, 지원 catalog 없음), `LLM_ERROR`(502), `LLM_OUTPUT_INVALID`(502, intent JSON 오류), `LLM_TIMEOUT`(504).

### 2.1 Mock LLM 시나리오 (provider=mock 전용)
요청 헤더 `X-Mock-Scenario`: `normal`, `malformed`(모든 시도에서 깨진 Express), `malformed_once`(첫 시도만), `unknown_ref`(미발급 matchRef 사용), `invalid_intent`, `slow:{ms}`, `error:{status}`. provider가 mock이 아니면 400.

`results[]` 항목(Harness가 정규화한 최소 정보): `{matchRef, title, startSec, endSec, score, rank}` — 파일 경로 없음. `title`은 `결과 {rank}`이며 파일명을 쓰지 않는다. `score`는 검색 응답 값을 그대로 쓴다.

## 3. Harness ↔ sentrysearch-service (`contracts/sentrysearch-service.openapi.json`)
| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/v1/search/text` | `{query, topK (1..50), dedupeThreshold?, minScore?}` | `{results: [{sourceRef, startSec, endSec, score}], index: IndexInfo, elapsedMs}` |
| POST | `/v1/search/image` | multipart: `image`, `topK`, ... | 동일 [후보, 미구현] |
| GET | `/v1/info` | — | `{provider: "mock"\|"sentrysearch", backend, model, modelFingerprint, device, dimensions, quantize, collection, indexManifest, sentrysearchCommit, egressPolicy, validatedAt}` (영상 루트 절대경로는 노출하지 않음) |
| GET | `/v1/index/stats` | — | SentrySearch `get_all_stats` 결과 정규화 [후보, 미구현] |
| GET | `/health/live` | — | 200 if process alive |
| GET | `/health/ready` | — | 200 only after model load + warmup |

- `sourceRef`: 설정된 `VIDEO_ROOT` 기준 상대 경로(POSIX 구분자). 루트 밖 결과는 서비스가 제외하고 경고 로그.
- `score`: SentrySearch `similarity_score` 원값(0..1 범위 가정은 검증 대상 — [확인 필요]: cosine 기반 값 범위 실측).
- `IndexInfo`: `{backend, model, collection}` — Mac(MLX)/Linux(CUDA) 인덱스 비호환 때문에 재현성 기록에 필수.
- 오류 코드: `MODEL_NOT_READY`(503), `QUEUE_FULL`(429), `INDEX_BACKEND_MISMATCH`(500), `INVALID_REQUEST`(400), `BACKEND_ERROR`(502).

### 3.1 Mock 시나리오 (provider=mock 전용)
요청 헤더 `X-Mock-Scenario`: `normal`, `empty`, `slow:{ms}`, `error:{4xx|5xx}`, `timeout`, `malformed`(스키마 위반 응답). provider=sentrysearch에서 이 헤더가 오면 400. 결과는 `datasets/public/mock-search-fixtures.yaml`의 고정값이며 실제 검색 결과가 아니다.

## 4. Catalog
- 표준 catalog: A2UI `catalog_definition.json`(v1.0) 준수. 위치 `catalogs/video/v1/catalog.json`, Basic Catalog와 혼합 사용.
- catalogId: `https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json` (`.invalid`: 네트워크로 조회하지 않는 식별자).
- `VideoResultList {items, selection}`: `items`는 `results[]` 배열, `selection`은 `{matchRef, startSec, endSec}`. 항목 선택은 action 없이 `selection` 양방향 바인딩으로 처리한다.
- `VideoPlayer {source}`: `source`는 `{matchRef, startSec, endSec}`. `startSec`부터 재생하고 `endSec`에서 멈춘다. 미디어 URL은 Renderer의 API 계층이 matchRef로 만든다.
- `currentTime` 양방향 바인딩은 [후보]다.
- 의미 메타데이터 [가설]: `catalogs/video/v1/catalog.semantic.json` 별도 파일. 표준 catalog를 변경하지 않음. 형식은 RESEARCH §7.1 결과로 확정.
- 일치 검사: 프론트엔드 컴포넌트 구현 목록 ↔ catalog 컴포넌트 목록 ↔ props 스키마 일치를 테스트로 검증.

## 5. Action
- Renderer는 A2UI `action` 메시지를 그대로 Harness로 전달.
- Harness는 action `name` 허용 목록(업무별), `context` 스키마, 참조된 matchRef의 세션 소유를 검증.
- 구현된 Action: `video.search.refine` — `context: {query: string(1..500)}`, 새 Generation을 시작한다. 결과 선택과 재생은 data binding으로 처리해 서버로 보내지 않는다.
- 거부: 허용 목록 밖 name·context 형식 오류 → 400, 다른 세션의 Surface → 404.

## 6. 상태 저장 (Harness 내부)
| 테이블 | 핵심 필드 |
|---|---|
| sessions | sessionId, createdAt, profile |
| generations | generationId, sessionId, state, request, intent, diagnostics, startedAt, endedAt, errorCode |
| events | generationId, seq, type, payload(JSON), createdAt |
| match_refs | matchRef, generationId, sessionId, sourceRef, startSec, endSec, score, indexInfo, expiresAt |
| surface_snapshots | sessionId, surfaceId, revision, messages(JSON), catalogVersions |

## 7. 영상 수집 manifest (`contracts/media-manifest.schema.json`, ADR-009)
- 생산자: sentrysearch-service 수집 도구(`scripts/ingest-media.sh <profile>`). 소비자: Harness(기동 시 1회 읽고 검증), [단계 3] sentrysearch-service real provider.
- 원천은 pydantic 모델 `sentrysearch_service.domain.media.MediaManifest`다. `scripts/export-contracts.sh`가 스키마를 내보내고, pytest가 드리프트를 검사한다.
- 주요 필드: `version`(현재 1), `configSha256`(수집 설정 지문), `engine`(PyAV·imageio-ffmpeg 버전), `items[]`.
  - `items[].sourceRef`: 원본 루트 기준 상대 경로(검색 결과의 `sourceRef`와 같은 값).
  - `items[].probe`: 컨테이너, 표준 코덱 이름(예: `av1`, 디코더 이름 아님), 해상도, 길이, 원본 시작 오프셋.
  - `items[].index`: SentrySearch가 인덱싱할 파일 `{root: source|work, ref}`.
  - `items[].playback[]`: 재생 후보 `{root, ref, mimeType, role: original|proxy}`. 순서대로 브라우저가 시도한다.
- 모든 파생본의 시간축은 0초 시작이다. 검색 결과 구간은 원본·후보 모두에 같은 값으로 적용한다.
- Harness 검증: 알 수 없는 필드·필수 필드 누락, 안전하지 않은 경로, 루트 밖(링크 포함)·없는 파일, 중복 `sourceRef`, 길이 ≤ 0, 후보 없음 → 기동 실패.

