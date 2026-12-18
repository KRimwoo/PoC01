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
| GET | `/api/library` | 수집 목록 `[{id, title, durationSec}]`. id는 sourceRef SHA-256의 앞 16자리(순서와 무관, 경로 비노출). 제목은 `Media:TitlesFile`의 값, 없으면 "영상 NN" |
| GET | `/api/library/{id}/preview` | 전체 길이의 25% 지점 JPEG. 잘못된 순번이나 추출 실패는 404 |
| GET | `/api/media/{matchRef}/thumbnail` | 검색 구간 중간 지점 JPEG. 잘못된 참조, 만료, 추출 실패는 404 |
| GET | `/api/media/{matchRef}/sources` | 재생 후보 `{durationSec, sources: [{url, type}]}` (ADR-009). `url`은 `/api/media/{matchRef}/{index}`, `type`은 codecs 포함 MIME. 미발급·만료·형식 오류 참조는 404 |
| GET | `/api/media/{matchRef}/{index}` | 후보 영상 바이트, HTTP Range 지원(206). 범위 밖 index는 404 |
| GET | `/api/debug/generations/{id}` | Debug Inspector용: 상태·intent·진단·이벤트. `Harness:EnableDebugEndpoints=true`일 때만, 아니면 404 |
| GET | `/api/info` | 프로파일, `composeStrategy`(결과 화면 생성 방식), 기동 시 확인한 두 서비스의 `/v1/info` |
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
| `generation.state` | `{generationId, elapsedMs, state, detail?}` | `planning/searching/composing` |
| `a2ui.messages` | `{generationId, surfaceId, messages: A2UI v1.0 Agent→Renderer 메시지 배열}` | 검증 완료된 메시지만 |
| `generation.completed` | `{generationId, elapsedMs, summary: {resultCount, fallbackUsed, taskContract?}}` | 종료 이벤트 |
| `generation.failed` | `{generationId, elapsedMs, code, message}` | 종료 이벤트 |
| `generation.cancelled` | `{generationId, elapsedMs}` | 종료 이벤트 |
| (주석 행) | — | 15초 간격 `: heartbeat` SSE 주석. 이벤트가 아니므로 seq를 쓰지 않는다 |

규칙: 종료 이벤트 이후 해당 Generation 이벤트 없음. 재연결 시 Harness는 `seq > lastSeq` 이벤트를 저장소에서 재전송.

Surface 규칙
- Progress Surface `progress-{generationId}`: Generation 시작 직후 생성하고, 단계가 바뀔 때 `updateDataModel`로 갱신한다(`/progress/stage`, `/progress/message`). 실패하면 `failed` 단계로 갱신한다. 완료 후에도 삭제하지 않는다.
- 결과 Surface `result-{generationId}`: 검증을 통과한 메시지만 보낸다.
- Renderer는 현재 Generation의 Surface만 표시한다.

`elapsedMs`는 서버 작업 시작부터 이벤트 생성까지의 누적 밀리초다. 단계별 시간은 다음 단계 또는 종료 시점과의 차이로 계산한다. 이전 저장 이벤트에는 값이 없을 수 있다. 화면 구성 시간에 브라우저 렌더링이나 썸네일 요청은 포함되지 않는다.

UC01에서 `VideoWorkflow__EnableTaskContract=true`(필수 설정, `appsettings.json`의 값은 true)이면 완료 이벤트의 `summary.taskContract`는 최종 화면이 검증을 통과했음을 뜻한다. `rejected` 배열에는 최초 화면의 거부 사유(`surface`, `results`, `playback`, `references`, `refine`, `empty`, `chart`)가 담긴다. 안내 문구의 내용은 검사하지 않는다(ADR-011 §2). 처음부터 템플릿을 쓰거나 SDK가 먼저 대체했으면 이 배열은 비어 있을 수 있다. 기본 화면도 검증에 실패하면 결과를 전송하지 않고 `UI_CONTRACT_INVALID` 또는 `UI_REFERENCE_INVALID`로 종료한다. 플래그를 꺼도 미발급 참조 검사는 유지한다.

실패 코드 (`generation.failed.code`): `INTENT_FAILED`, `INTENT_REJECTED`(허용 목록 밖 workflow, 범위 밖 query/topK), `SEARCH_FAILED`, `SEARCH_RESPONSE_INVALID`(계약 위반, 안전하지 않은 sourceRef, startSec > endSec 등), `COMPOSE_FAILED`, `UI_REFERENCE_INVALID`, `UI_CONTRACT_INVALID`(기본 화면까지 UC01 화면 계약 위반, ADR-011), `MEDIA_NOT_PREPARED`(검색된 영상이 수집 manifest에 없음, ADR-009), `INTERNAL_ERROR`.

## 2. Harness ↔ a2ui-service (`contracts/a2ui-service.openapi.json`)
서비스는 무상태. 필요한 문맥은 요청에 모두 포함.

| Method | Path | 요청 | 응답 |
|---|---|---|---|
| POST | `/v1/intent` | `{text, allowedWorkflows[], locale}` | `{intent: {workflow, query, sort?, filters?, topK}, diagnostics}` |
| POST | `/v1/surfaces/progress` | `{surfaceId, stage, message, rendererCapabilities, priorMessages[]}` | `{messages[]}`. priorMessages가 비어 있으면 `createSurface`, 있으면 `updateDataModel` |
| POST | `/v1/surfaces/compose` | `{surfaceId, task: "video.search.v1", query, results[], priorMessages[], rendererCapabilities, options: {format: "express", maxAttempts: 1..5, strategy: "baseline"\|"fallback_only"\|"dynamic"\|"adaptive", requestText?}}` | `{messages[], fallbackUsed, diagnostics}` |
| POST | `/v1/validate` | `{messages[], priorMessages[], rendererCapabilities}` | `{valid, errors[]}` |
| GET | `/v1/catalogs` | — | `{catalogs: [{catalogId, protocolVersion}]}` |
| GET | `/health/live`, `/health/ready` | — | — |
| GET | `/v1/info` | — | `{llm: {provider, serverMode, baseUrlHost, model, serverVersion, modelFingerprint, structuredOutputMode, sampling}, egressPolicy, sdkVersions, validatedAt}` (비밀값 제외, ADR-006) |

`diagnostics`: `{attempts, inputTokens, outputTokens, llmLatencyMs[], validationErrors[], repairActions[], strategy, fallbackReason}` — 벤치마크 지표의 원천. 측정 불가 값은 null(추정 금지). 한 번이라도 토큰 수를 모르면 합계도 null.

compose 처리 (ADR-008)
- `adaptive`는 요청과 후보 요약으로 검토 목적을 고르고 다중 검토와 점수 비교 필요성을 따로 적용한다(ADR-012, ADR-014). 검토용 VideoGrid는 후보가 2건 이상일 때만 사용하며 자체 확대 플레이어를 포함한다.
- SSE 진행 이벤트의 선택 필드 `previousOutput`은 searching에서 분석 결과, composing에서 공개 가능한 검색 결과를 담는다. 프론트는 화면 메시지와 완료 요약도 단계별로 표시한다.
- `dynamic`은 원문 `options.requestText`(생략하면 query)를 모델에 전달한다. 모델은 player, list, chart를 배치한 행 배열만 생성한다. 서비스가 검색 결과·선택·재검색을 연결하고 SDK로 컴파일한다. 결과가 없으면 기본 화면을 쓴다. 검증을 켠 경우 `summary.taskContract.dynamic`이 true일 때만 동적 배치가 최종 채택된 것이다.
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
- `VideoScoreChart {items, selection}`은 모든 후보에 숫자 점수가 있을 때 목록 또는 그리드와 같은 결과 및 선택 경로에 연결한다. 그리드가 있으면 대표 view는 grid다. 막대를 누르면 해당 구간이 선택된다.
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


### 비행 기록 선택 필드 (ADR-013)

- GET `/api/library`의 항목에 `hasFlightData`를 포함한다. GET `/api/media/{matchRef}/sources`의 `flight`는 null 또는 선택 구간의 second, altitude(m), vehicleAvailable 표본 배열이다.
- 화면 구성 요청 및 결과 모델에는 영상 유사도 `score` 또는 기록 기반 `evidence` 중 하나만 둔다. 실제 측정값을 유사도 차트로 보내지 않는다.

### 복합 검색 실험 (ADR-015)

- A2UI intent의 선택 필드 `scene`은 원문에서 추출한 장면 표현이다. 일반 질문에서는 비거나 생략될 수 있다.
- SentrySearch `POST /v1/search/text`의 `scoreAllChunks` 기본값은 false다. true일 때 실제 인덱스의 전체 1~2,000구간 점수를 반환한다. 이 요청에서는 topK가 중간 결과를 제한하지 않는다. minScore와 동시 사용은 거부하며 명세의 구간 수와 결과가 다르면 실패한다.
- SSE 검색 시작 시 previousOutput.source가 combined이면 scene과 원문 query를 함께 확인한다. 화면 구성 시작 시 previousOutput.combined는 scene, condition, scanned, candidates, linked, cutoff, explanation을 제공한다. 개별 후보에는 영상 유사도와 실측값을 evidence로 담는다. 비행 기록으로 계산한 정렬값은 유사도로 노출하지 않는다.

## 후속 질문과 경로 제안

의도 응답의 선택 필드 `route`는 visual, telemetry, combined, previous 중 하나다. 검색 시작 이벤트의 previousOutput.suggestedRoute는 모델 제안이고 source는 적용 경로다. previous이면 previousAction으로 작업을 구분한다. 화면 구성 시작 이벤트의 previousOutput.previousCount는 비교 전 후보 수다. [세션 범위](adr/ADR-016-previous-results.md) 참조.

## 선택적 세부 검색

두 번째 서비스도 기존 POST /v1/search/text 계약과 scoreAllChunks를 사용한다. 검색 완료 시 previousOutput.combined.detail은 미사용이면 null이고 사용 시 scanned(전체 세부 구간 수), cutoff(세부 선별 점수), retained(세부 후보와 겹친 1차 후보 수)를 담는다. 이전 이벤트는 이 필드가 없을 수 있다.

## 영상 추정

GET /api/library의 hasMotionData는 움직임 분석 자료가 있는 영상에만 true다. 검색 단계의 source와 결과의 backend는 motion이다. 검색 결과 motion은 videos, analyzed, unknown, windowSec, usedTelemetry(false)를 담는다. 결과별 evidence는 방향과 화면 축척 변화를 담으며 거리나 고도 단위를 사용하지 않는다.

영상 추정 결과의 첫 구간은 GET /api/media/{matchRef}/thumbnail?frame=start, middle, end로 차례로 읽는다. 생략 시 중간 시각, end는 종료 0.15초 전을 사용한다. 정의되지 않은 frame 값은 400으로 거부한다.

### 드문 장면과 비행 기록 원본 형식

- POST /v1/search/text 요청의 highlights는 기본 false다. true이면 query는 표시용이고 전체 실영상 인덱스 2~2,000구간에서 드문 후보를 선별한다. scoreAllChunks=true, minScore, dedupeThreshold와 함께 쓰면 400이다. score는 가까운 최대 10개 구간과의 평균 코사인 거리다. Harness는 SSE 검색 결과에 highlights=true와 개별 evidence를 전달하고 유사도 차트용 score는 제거한다.
- GET /api/library의 flightSourceFormat은 비행 기록 원본 형식이다. AirLock+는 CSV, 원본 정보가 없으면 null이다. 검색용 FlightIndexFile은 JSON이다.

### 품질 비교 (ADR-020)

GET /api/library의 hasGyroData는 영상별 자이로 기록 유무다. GET /api/media/{matchRef}/sources의 gyro는 원본과 시작·종료 시각이 모두 일치하는 경우에만 startSec, endSec, rotation, jitter를 담는다. 회전 속도와 변동 RMS는 °/s 단위다. 품질 검색도 일반 영상 검색과 같이 개별 영상의 matchRef와 score를 사용한다.


### 검색 대상 선택과 목록 재생

- `GET /api/library/{id}/play`는 목록의 공개 ID로 첫 재생 후보를 반환한다. HTTP Range 요청을 지원한다.
- `POST /api/generations`와 `POST /api/actions`의 선택 필드 `videoIds`는 목록 ID 배열이다. 생략 시 전체를 대상으로 한다. 빈 배열, 중복 ID, 미등록 ID는 검색 전에 400으로 거부한다.
- Harness가 ID를 내부 참조로 변환한다. 검색 서비스의 `sources`는 벡터 검색과 희소 장면 순위 계산 전에 적용되며, 비행 기록과 움직임은 Harness에서 같은 범위로 제한한다.

### VideoMetrics

`adaptive`의 결과에는 구간 내 최고 고도 `peakAltitudeM`, 고도 순변화 `deltaAltitudeM`, 기체 회전 `rotationDps`, 자이로 변동 `jitterDps`가 선택적으로 포함된다. 단위는 각각 m, m, °/s, °/s RMS다. 누락은 측정값 0과 구별한다. 점수와 별도이며 검색 순위에 영향을 주지 않는다.
