# CONTRACTS

이 문서는 계약의 설명서다. 기계 판독 가능한 단일 원천은 `contracts/` 디렉터리(단계 1에서 생성)이며, 둘이 다르면 `contracts/`가 우선한다. 모든 계약은 초안 v0이고, 단계 2 구현 중 확정한다.

공통 규칙
- JSON, UTF-8, 필드명 camelCase. 시간은 초 단위 실수(`*Sec`) 또는 RFC 3339 UTC.
- 모든 외부 입력은 수신 측에서 런타임 스키마 검증.
- 오류 응답은 RFC 9457 Problem Details: `{type, title, status, detail, code, traceId}`.
- 버전: URL 경로 `/v1`. 파괴적 변경 시 `/v2` 추가.

## 1. Renderer ↔ Harness

### 1.1 REST
| Method | Path | 설명 |
|---|---|---|
| POST | `/api/sessions` | 세션 생성 → `{sessionId}` |
| POST | `/api/generations` | `{sessionId, text, rendererCapabilities}` → 202 `{generationId, eventsUrl}` |
| GET | `/api/generations/{id}/events` | SSE 스트림 (`Last-Event-ID` 지원) |
| POST | `/api/generations/{id}/cancel` | 취소 → 202 |
| POST | `/api/actions` | `{sessionId, surfaceId, action, dataModel?}` (A2UI `action` 메시지 원형 포함) → 202 `{generationId?}` |
| GET | `/api/media/{matchRef}` | 영상 바이트, HTTP Range 지원 |
| GET | `/api/debug/generations/{id}` | Debug Inspector용: 이벤트·진단 (개발 프로파일 한정) |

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
| `heartbeat` | `{}` | 15초 간격 [후보] |

규칙: 종료 이벤트 이후 해당 Generation 이벤트 없음. 재연결 시 Harness는 `seq > lastSeq` 이벤트를 저장소에서 재전송.

## 2. Harness ↔ a2ui-service (`contracts/a2ui-service.openapi.yaml`)
서비스는 무상태. 필요한 문맥은 요청에 모두 포함.

| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/v1/intent` | `{text, allowedWorkflows[], locale}` | `{intent: {workflow, query, sort?, filters?, topK}, diagnostics}` |
| POST | `/v1/surfaces/progress` | `{surfaceId, stage, message}` | `{messages[], diagnostics}` |
| POST | `/v1/surfaces/compose` | `{surfaceId, task: "video.search.v1", results[], priorMessages[], rendererCapabilities, options: {format: "express"\|"direct_json", maxAttempts, strategy}}` | `{messages[], diagnostics}` |
| POST | `/v1/validate` | `{messages[], priorMessages[]}` | `{valid, errors[]}` |
| GET | `/v1/catalogs` | — | catalog id·버전 목록 |
| GET | `/health/live`, `/health/ready` | — | — |
| GET | `/v1/info` | — | `{llm: {provider, serverMode, baseUrlHost, model, serverVersion, modelFingerprint, structuredOutputMode, sampling}, egressPolicy, sdkVersions, validatedAt}` (비밀값 제외, ADR-006) |

`diagnostics`: `{attempts, inputTokens?, outputTokens?, llmLatencyMs[], validationErrors[], repairActions[], strategy}` — 벤치마크 지표의 원천. 측정 불가 값은 null(추정 금지).

`results[]` 항목(Harness가 정규화한 최소 정보): `{matchRef, title, startSec, endSec, score, rank}` — 파일 경로 없음.

## 3. Harness ↔ sentrysearch-service (`contracts/sentrysearch-service.openapi.yaml`)
| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/v1/search/text` | `{query, topK (1..50), dedupeThreshold?, minScore?}` | `{results: [{sourceRef, startSec, endSec, score}], index: IndexInfo, elapsedMs}` |
| POST | `/v1/search/image` | multipart: `image`, `topK`, ... | 동일 |
| GET | `/v1/info` | — | `{provider: "mock"\|"sentrysearch", backend, model, modelFingerprint, device, dimensions, quantize, collection, indexManifest, sentrysearchCommit, egressPolicy, validatedAt}` (영상 루트 절대경로는 노출하지 않음) |
| GET | `/v1/index/stats` | — | SentrySearch `get_all_stats` 결과 정규화 |
| GET | `/health/live` | — | 200 if process alive |
| GET | `/health/ready` | — | 200 only after model load + warmup |

- `sourceRef`: 설정된 `VIDEO_ROOT` 기준 상대 경로(POSIX 구분자). 루트 밖 결과는 서비스가 제외하고 경고 로그.
- `score`: SentrySearch `similarity_score` 원값(0..1 범위 가정은 검증 대상 — [확인 필요]: cosine 기반 값 범위 실측).
- `IndexInfo`: `{backend, model, collection}` — Mac(MLX)/Linux(CUDA) 인덱스 비호환 때문에 재현성 기록에 필수.
- 오류 코드: `MODEL_NOT_READY`(503), `QUEUE_FULL`(429), `INDEX_BACKEND_MISMATCH`(500), `INVALID_REQUEST`(400), `BACKEND_ERROR`(502).

### 3.1 Mock 시나리오 (provider=mock 전용)
요청 헤더 `X-Mock-Scenario` 또는 설정값: `normal`, `empty`, `slow:{ms}`, `error:{status}`, `timeout`, `malformed`(스키마 위반 응답). provider=sentrysearch에서 이 헤더가 오면 400.

## 4. Catalog
- 표준 catalog: A2UI `catalog_definition.json`(v1.0) 준수. 위치 `catalogs/video/v1/catalog.json`, Basic Catalog와 혼합 사용.
- 커스텀 컴포넌트 후보(초기 UC01): `VideoPlayer`(matchRef, startSec, endSec, `currentTime` 양방향 바인딩), `VideoResultList`(결과 배열 바인딩, 선택 시 action).
- 의미 메타데이터 [가설]: `catalogs/video/v1/catalog.semantic.json` 별도 파일. 표준 catalog를 변경하지 않음. 형식은 RESEARCH §7.1 결과로 확정.
- 일치 검사: 프론트엔드 컴포넌트 구현 목록 ↔ catalog 컴포넌트 목록 ↔ props 스키마 일치를 테스트로 검증.

## 5. Action
- Renderer는 A2UI `action` 메시지를 그대로 Harness로 전달.
- Harness는 action `name` 허용 목록(업무별), `context` 스키마, 참조된 matchRef의 세션 소유를 검증.
- 초기 Action: `video.play`(로컬 처리, 서버 전송 불필요 → `functionCall` 또는 data binding), `video.search.refine`(새 Generation), `result.select`.

## 6. 상태 저장 (Harness 내부)
| 테이블 | 핵심 필드 |
|---|---|
| sessions | sessionId, createdAt, profile |
| generations | generationId, sessionId, state, request, intent, startedAt, endedAt, errorCode |
| events | generationId, seq, type, payload(JSON), createdAt |
| match_refs | matchRef, generationId, sessionId, sourceRef, startSec, endSec, indexInfo, expiresAt |
| surface_snapshots | sessionId, surfaceId, revision, messages(JSON), catalogVersions |
