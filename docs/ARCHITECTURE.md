# ARCHITECTURE

상태 표기: **[확정]** 승인된 설계 / **[후보]** 구현 중 검증 후 확정 / **[가설]** 연구 대상 / **[확인 필요]** 미확인 사실

## 1. 설계 근거 요약
- A2UI와 SentrySearch 모두 독립 HTTP API 서버를 제공하지 않는다 ([references](references/source-analysis-2026-12-14.md)). 두 서비스의 HTTP 계층은 직접 구현한다.
- A2UI Agent SDK에는 C# 구현이 없다. Harness(C#)와 A2UI 기능(Python)은 HTTP로 분리한다 ([ADR-001](adr/ADR-001-service-structure.md)).
- SentrySearch는 CLI subprocess가 아닌 Python 모듈 직접 호출 Wrapper로 연동한다 ([ADR-002](adr/ADR-002-sentrysearch-integration.md)).

## 2. 구성도 [확정]
```
┌──────────────────────────── Browser ────────────────────────────┐
│ Web Core Renderer: React + @a2ui/react + @a2ui/web_core          │
│  - MessageProcessor, Surface 마운트, 커스텀 컴포넌트, Debug Inspector │
└───────────────┬───────────────────────────────▲──────────────────┘
        REST (요청, Action, 취소)          SSE (Generation 이벤트, A2UI 메시지)
┌───────────────▼───────────────────────────────┴──────────────────┐
│ Core Harness: ASP.NET Core (.NET 10)                              │
│  Api · Core(Generation 상태기계, 검증·정규화) · Infrastructure(SQLite, HTTP 클라이언트, 미디어) │
└───────┬────────────────────────────────────────────┬─────────────┘
        │ HTTP/JSON (contracts/a2ui-service)          │ HTTP/JSON (contracts/sentrysearch-service)
┌───────▼──────────────────────┐        ┌────────────▼───────────────────────────┐
│ a2ui-service (Python FastAPI)│        │ sentrysearch-service (Python FastAPI)   │
│ a2ui-agent-sdk (+experimental)│       │ provider: mock | sentrysearch           │
│ 의도추론·Prompt·파싱·검증·(Repair)│       │ backend: mlx(macOS) | local(CUDA)       │
└───────┬──────────────────────┘        └────────────┬───────────────────────────┘
        │ OpenAI 호환 API                              │ Python import
   vLLM (Linux 기존) / Mock LLM / 로컬 LLM          SentrySearch 모듈 + ChromaDB 인덱스
```

## 3. 모듈 책임
| 모듈 | 책임 | 하지 않는 것 |
|---|---|---|
| Web Core Renderer | 사용자 입력, Harness REST/SSE 연동, `MessageProcessor`로 A2UI 메시지 적용, 커스텀 컴포넌트 등록, 화면·사용자 상태, Action 전송, Debug Inspector | 서비스 직접 호출, 영상 경로 처리 |
| Core Harness | 세션·권한·입력 검증, generationId 발급, Generation 상태기계, 서비스 호출 오케스트레이션, 검색 결과 검증·정규화, matchRef 발급·미디어 Range 스트리밍, SSE 전송·재전송, 상태 저장(SQLite), 프로파일 가드 | LLM 직접 호출, A2UI 메시지 생성 |
| a2ui-service | 의도 추론, Catalog 관리·Pruning, Prompt 생성, LLM Provider 선택·검증(§10), LLM 호출, A2UI 파싱·컴파일·검증(SDK), Progress 템플릿 생성, (연구) Repair·Task Contract | 상태 보유(무상태), 영상 검색 호출 |
| sentrysearch-service | 모델 상주, 텍스트·이미지 검색, 인덱스 정보·호환성 검증, Mock 시나리오 재현 | 인덱싱(초기 범위 밖, CLI 사용), 클립 트리밍(초기 범위 밖) |
| Benchmark | 시나리오 실행, 지표 수집, Baseline/Extended 비교 | 서비스 내부 직접 접근 |

공통 플랫폼과 영상 특화 분리 [확정]: Harness의 Generation·SSE·저장·검증 프레임워크와 a2ui-service의 생성·검증 파이프라인은 업무 중립이다. 영상 특화 요소(검색 워크플로, `video.search.v1` 업무 정의, 영상 catalog, matchRef 미디어)는 별도 네임스페이스/패키지(`Harness.Core.Video*`, `catalogs/video/`, `services/sentrysearch-service`)에 둔다.

## 4. 처리 시퀀스 (UC01) [확정, 세부는 후보]
브리프 §5의 16단계를 소스 분석에 따라 수정했다. 수정 사항은 굵게 표시.

1. 사용자가 Renderer에 자연어 요청 입력.
2. Renderer → Harness `POST /api/generations` (sessionId, text, rendererCapabilities).
3. Harness: 세션·입력 길이·권한 검증, generationId 발급, 상태 `accepted`, SSE 스트림 준비. 응답 202 + generationId.
4. Harness → a2ui-service `POST /v1/intent` (승인된 문맥만 전달).
5. a2ui-service → LLM: **JSON Schema 기반 structured output**으로 `{workflow, query, sort, filters}` 추론.
6. 의도 후보 반환. **Harness가 workflow 허용 목록·필드 범위를 다시 검증**(서비스 결과도 신뢰하지 않음).
7. Harness → a2ui-service `POST /v1/surfaces/progress`. **LLM 없이 고정 Express 템플릿을 SDK로 컴파일·검증.** (구현상 Progress는 요청 수락 직후 `planning` 단계부터 만들고, 이후 단계마다 `updateDataModel`로 갱신한다.)
8. Harness → SSE: `generation.started`, `a2ui.messages`(Progress Surface). 상태 `searching`.
9. Harness → sentrysearch-service `POST /v1/search/text` (`video.search.v1`).
10. Harness: 응답 스키마·점수 범위·시간 범위(start<end, ≥0)·sourceRef 허용 루트 검증, 정규화, **matchRef 발급(sourceRef는 Harness DB에만 저장)**.
11. Harness → a2ui-service `POST /v1/surfaces/compose` (정규화된 최소 결과 + matchRef + 기존 surface 메시지). 상태 `composing`.
12. a2ui-service → LLM: **Express 형식**(Baseline) 생성 요청. Catalog는 업무에 맞게 Pruning.
13. SDK로 파싱·컴파일·검증. 실패 시 Baseline은 SDK eval 방식과 동일한 단순 재시도(설정된 횟수), Extended는 Repair 전략([가설], RESEARCH 참조). 최종 실패 시 **a2ui-service가** 고정 Fallback 템플릿을 같은 SDK로 컴파일해 `fallbackUsed=true`와 사유를 함께 반환(ADR-008 §1).
14. Harness: 응답 메시지 재검증(참조된 matchRef가 이 Generation에서 발급된 것인지 확인), 저장. 미발급 참조가 있으면 `strategy=fallback_only`로 다시 요청(ADR-008 §2).
15. Harness → SSE: `a2ui.messages`, `generation.completed`.
16. Renderer가 화면 갱신. 사용자 Action(재생 선택 등)은 `POST /api/actions`로 Harness에 전달, 필요 시 새 Generation 시작.

## 5. Generation과 Surface [확정]
| 구분 | Generation | Surface |
|---|---|---|
| 정의 | 본 프로젝트의 요청 실행 단위 | A2UI의 논리적 화면 단위 |
| ID | `generationId` (Harness 발급, ULID) | `surfaceId` (Harness가 규칙으로 할당: `progress-{gen}`, `result-{gen}` 등) |
| 생명주기 | `accepted → planning → searching → composing → completed / failed / cancelled` | `createSurface`로 생성, `update*`로 갱신, `deleteSurface`로 종료 |
| 종료 조건 | 최종 이벤트(`completed`/`failed`/`cancelled`) 1회 송신 | Harness 정책. Progress는 삭제하지 않고 완료·실패 단계로 남긴다(ADR-008 §4) |
| 관계 | 1 Generation → 0..N Surface 메시지 | Surface는 Generation을 넘어 유지될 수 있음(세션 단위) |

동시 요청 [후보]: 세션당 활성 Generation 1개. 새 요청 시 기존 Generation을 `cancelled` 처리(설정으로 거부 모드 선택 가능).

취소: `POST /api/generations/{id}/cancel` → 진행 중 서비스 HTTP 호출에 CancellationToken 전파 → `generation.cancelled` 송신.

## 6. 스트리밍 정책 [확정: Baseline / 가설: 확장]
- **모델 스트리밍**(LLM→a2ui-service)과 **브라우저 스트리밍**(Harness→Renderer)은 분리한다.
- Baseline: Surface 단위로 **검증 완료 후 전달**. 검증되지 않은 메시지는 브라우저에 가지 않는다.
- 확장 실험: SDK `open_stream`으로 블록 단위 점진 전달(최초 UI 시간 단축 vs 부분 실패 시 롤백 비용) — BENCHMARK에서 비교.
- SSE 재연결: 이벤트 id = `{generationId}:{seq}`. `Last-Event-ID` 수신 시 저장된 이벤트를 seq 이후부터 재전송. Renderer는 seq 중복을 무시하고 역순을 감지하면 Surface 상태를 서버 스냅샷으로 재동기화.

## 7. 의존성 규칙과 강제 수단 [확정]
| 규칙 | 강제 수단 |
|---|---|
| frontend는 Harness API 클라이언트(`src/api/`)만 통해 네트워크 호출 | 소스 스캔 테스트 `tests/architecture/networkBoundary.test.ts` |
| frontend에서 A2UI SDK는 `src/a2ui/`에서만 import | dependency-cruiser `a2ui-sdk-only-in-adapter` |
| frontend 순환 참조 금지 | dependency-cruiser `no-circular` |
| Harness: Api → Core ← Infrastructure, Core는 ASP.NET/HTTP/SQLite에 의존 금지 | 프로젝트 참조 구조 + NetArchTest |
| Harness 공통 모듈이 Video 특화 네임스페이스에 의존 금지 | NetArchTest |
| Python 서비스 내부: api → domain ← adapters | import-linter |
| sentrysearch-service에서 SentrySearch 모듈 import는 `adapters/sentrysearch_adapter.py` 한 곳 | pytest AST 검사 `tests/test_import_boundaries.py` |
| a2ui-service에서 `a2ui.experimental`, LLM 클라이언트 import 위치 제한 | 동일 |
| 계약 드리프트 | `contracts/*.openapi.json`과 구현 생성물 비교 테스트 (`scripts/export-contracts.sh`로 갱신) |
| Mock 오사용 | 기동 가드 + 통합 테스트 |

## 8. 저장 [후보]
SQLite(Harness 단독 소유): `sessions`, `generations`, `events`(SSE 이벤트 로그, 재전송·Replay 원천), `match_refs`(matchRef → sourceRef, start/end, generationId, 만료), `surface_snapshots`. 서비스는 DB를 갖지 않는다(sentrysearch-service의 ChromaDB 인덱스 제외).

## 9. 미디어 제공 [확정]
수집(ingest) 단계와 재생 후보 [확정, ADR-009]
- 원본 영상은 읽기 전용이다. sentrysearch-service의 수집 도구가 원본마다 재생본(VP9/Opus WebM, 브라우저가 직접 재생할 수 있는 원본이면 생략)과 인덱스용 MP4 사본(필요할 때만)을 만들고 `media-manifest.json`에 기록한다. 미디어 엔진은 패키지에 포함된 PyAV·imageio-ffmpeg이며 하드웨어 가속은 쓰지 않는다.
- `GET /api/media/{matchRef}/sources`: Harness가 matchRef → sourceRef → manifest 항목으로 해석해 재생 후보 목록을 준다. 후보는 순서 번호로만 가리킨다.
- `GET /api/media/{matchRef}/{index}`: 후보 파일을 HTTP Range로 제공한다. 원본 루트·작업 루트 밖 경로(링크 포함)는 차단한다(경로 정규화 후 prefix 검사).
- 트리밍하지 않는다. 구간은 start/end 메타데이터로 재생한다. 모든 파생본의 시간축은 0초 시작이다.

## 10. AI 모델·추론 엔진 교체 구조 [확정 설계, 세부 확인 필요 항목 표기]
근거와 엔진별 실제 지원 범위: [ADR-006](adr/ADR-006-model-engine-configuration.md). 운영 절차: [DEPLOYMENT §3–§5](DEPLOYMENT.md).

### 10.1 원칙
- 애플리케이션 코드에는 모델명, 모델 경로, 서버 주소, backend, device, 추론 파라미터를 두지 않는다. 모두 외부 설정으로 받는다.
- 생성형 LLM 설정(a2ui-service)과 영상 임베딩 설정(sentrysearch-service)은 서로 다른 파일, 서로 다른 서비스가 소유한다. 한쪽을 바꿔도 다른 쪽은 재기동하지 않는다.
- Provider는 설정에 명시된 것만 생성한다. 기본 Provider, 자동 대체, 외부 API로의 Fallback은 없다.

### 10.2 LLM Provider (a2ui-service)
```
LlmProvider (interface: complete(messages, schema?, params) -> LlmResult{text, usage, modelInfo})
 ├─ MockLlmProvider            시나리오: normal, malformed, slow, error, empty
 ├─ OpenAiCompatibleProvider   vLLM 등. structuredOutput: json_schema | vllm_structured_outputs | none
 └─ OllamaProvider             네이티브 /api/chat, structuredOutput: ollama_format | none
```
- `LlmResult.modelInfo`에는 서버가 보고한 모델 ID, 서버 버전, 실제 전송한 sampling 파라미터를 담는다. 이것이 diagnostics와 벤치마크 기록의 원천이다.
- 서버 운용 모드:
  - `external`: 기존 Linux vLLM 등 이미 실행 중인 서버를 재사용한다. 기동·종료는 우리 책임이 아니다.
  - `managed`: `scripts/llm-server/` 스크립트가 설정을 읽어 `vllm serve` 또는 `ollama serve`를 실행한다.
  - a2ui-service에서 두 모드의 차이는 `baseUrl` 하나뿐이다.

### 10.3 영상 임베딩 (sentrysearch-service)
```
SearchProvider (interface)
 ├─ MockSearchProvider
 └─ SentrySearchProvider   backend: local(CUDA/MPS/CPU) | mlx | litellm(proxy) | gemini | qwen-cloud
                           model: 별칭 | HF ID | 로컬 경로
```
- 모델은 서비스 프로세스 안에 상주한다(SentrySearch에 서버 모드가 없음).
- 기존 임베딩 추론 서버를 재사용하는 유일한 경로는 SentrySearch `litellm` 프록시 모드다. 이 모드는 OpenAI 형식 `/embeddings`에 영상을 data URI로 보낸다. 대상 서버가 영상 입력을 지원하는지는 [확인 필요]이므로 후보 경로로만 둔다.
- device는 SentrySearch가 cuda→mps→cpu 순으로 자동 선택한다. 설정의 `expectedDevice`는 선택이 아니라 **검증 조건**이다. 예를 들어 cuda를 기대했는데 CPU로 떨어지면 기동 실패다. GPU 지정은 `CUDA_VISIBLE_DEVICES`로 한다.

### 10.4 기동 시 검증 순서 (실패하면 프로세스 종료)
| 순서 | a2ui-service (LLM) | sentrysearch-service (임베딩) |
|---|---|---|
| 1 | 설정 스키마 검증 | 설정 스키마 검증 |
| 2 | 접속 주소 ↔ `aiEgressPolicy` 허용 목록 | 접속 주소(litellm 등) ↔ 허용 목록, 외부 backend 정책 |
| 3 | 모델 존재 확인(`/v1/models` 또는 `/api/show`), Ollama cloud 모델 거부 | `expectedDevice` 가용성, 로컬 경로 존재, 오프라인 강제(`HF_HUB_OFFLINE=1`, 설정 시) |
| 4 | 구조화 출력 smoke 요청 1회 | `get_embedder(backend, model=…)` 명시 초기화(기본값 gemini 생성 방지) |
| 5 | 서버 버전·모델 식별 기록 | `index-manifest.json` ↔ 설정 대조, collection 메타데이터(`get_backend`/`get_model`) 대조 |
| 6 | ready | warmup 쿼리(차원 불일치 검출) → ready |

Harness는 두 서비스의 `/v1/info`를 기동 시 수집한다. 프로파일 정책(예: `gpu`에서 mock 금지, `local-only`에서 외부 호스트 금지)을 위반하면 Harness도 기동하지 않는다.

### 10.5 인덱스 호환성
- SentrySearch collection은 backend+model로만 구분된다. dimensions, quantize, 청크·전처리 설정이 달라도 같은 collection에 섞일 수 있다.
- 그래서 인덱스 디렉터리마다 `index-manifest.json`을 둔다. 내용은 backend, 모델 참조, 모델 지문(HF 스냅샷 해시 또는 로컬 파일 해시), dimensions, quantize, chunkDuration/overlap, preprocess, SentrySearch commit, 생성 일시다.
- manifest가 없거나 불일치하면 기동 실패다. 재인덱싱 절차는 DEPLOYMENT §5에 있다.

## 11. 디렉터리 구조 [후보, 단계 1에서 확정]
```
frontend/                          React renderer, 커스텀 컴포넌트(VideoPlayer, VideoResultList …)
harness/src/Harness.{Api,Core,Infrastructure}/, harness/tests/
services/a2ui-service/             FastAPI + A2UI SDK, LLM Provider
services/sentrysearch-service/     FastAPI Wrapper (providers: mock | sentrysearch)
contracts/                         OpenAPI·SSE·설정 스키마 (단일 원천, CI 드리프트 검사)
config/{profiles,llm,embedding}/   설정 템플릿(*.example), 실제 값은 *.local (Git 제외)
catalogs/video/v1/                 catalog.json, catalog.semantic.json
datasets/public/                   공개 영상 manifest, 질의 세트 (영상 파일은 Git 제외)
benchmark/                         시나리오, 실행기 (결과는 Git 제외)
scripts/                           setup, verify, run-<profile>, index, fetch-public-videos, llm-server/, linux-discovery
docs/                              설계 문서, adr/, references/
```

## 복합 검색의 선택적 세부 검증

Harness → 기본 SentrySearch 및 별도 세부 SentrySearch → 같은 영상의 공통 시간대 → FlightIndex → 기존 A2UI 구성·검증 경로. 세부 서비스는 복합 질문에서만 호출하며 기본 서비스의 기동 상태 검사와 별도로 운영한다. [ADR-017](adr/ADR-017-detail-search.md)

## 영상 움직임 추정

원본 영상 → prepare_motion.py → 로컬 JSON → Harness MotionIndex → 근거가 있는 결과 → 기존 A2UI 구성 및 검증. 실측 기록은 별도 평가에서만 참조한다. [ADR-018](adr/ADR-018-motion-estimates.md)

### 구간 검토와 기준 영상 대조

검색 순위와 독립적으로 동기화된 영상 쌍을 오프라인에서 분석한다. prepare_visual_evidence.py가 각 프레임의 밝기 차이를 40 × 38 격자로 요약한다. 절대 밝기 차이의 칸별 평균을 정수로 반올림한 값이 20/255를 넘으면 해당 칸을 표시한다. 실험용 기준이며 실제 장애 정답으로 사용하지 않는다. Harness는 요청한 matchRef에 해당하는 [시작, 종료) 구간의 프레임별 개수와 최대 차이 프레임의 칸 번호만 전달한다. VideoGrid와 VideoPlayer는 같은 ReviewGuide를 사용한다. DifferenceMask는 최대 차이 프레임 정지 상태에서만 표시한다. 기준 자료가 없는 영상은 전후 재생과 감속 재생만 제공한다.
