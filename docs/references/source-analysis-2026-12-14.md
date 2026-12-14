# 공식 소스 분석 기록 (2026-12-14)

분석 방법: 공식 GitHub 저장소를 임시 디렉터리에 shallow clone하여 소스·문서를 직접 읽음. 이 기록의 모든 사실은 아래 commit 기준이며, 이후 버전에서 달라질 수 있다.

## 1. 분석 대상
| 대상 | URL | Commit | 일자 |
|---|---|---|---|
| A2UI | https://github.com/a2ui-project/a2ui | `a0281b025dc816c2c5f03f4122be1a4a64063381` | 2026-12-14 |
| SentrySearch | https://github.com/ssrajadh/sentrysearch | `526c9d0874a447ed080a099be72a4b94911959ae` | 2026-11-21 |
| vLLM (docs만 sparse) | https://github.com/vllm-project/vllm | `42dfe1d2f5c77d81d1d85f36690f6712cb4bc22a` | 2026-12-14 |
| Ollama (docs만 sparse) | https://github.com/ollama/ollama | `6c4c2f5299689ae20fda5a140368c459159185e8` | 2026-12-13 |

## 2. A2UI

### 2.1 버전 (저장소 내 package/spec 기준)
| 항목 | 값 | 근거 |
|---|---|---|
| 프로토콜 | v1.0 = current, v0.9.1/v0.9 = previous, v0.8 = deprecated | `specification/versions.json` |
| `@a2ui/web_core` | 0.18.0 | `typescript/core/web_core/package.json` |
| `@a2ui/react` | 0.17.1 (peer: react 17–19, zod ^3.25.76) | `typescript/renderers/react/package.json` |
| `@a2ui/agent` | 0.4.0 | `typescript/agents/a2ui_agent/package.json` |
| `a2ui-agent-sdk` (Py) | git 태그 기반 동적 버전, 의존: `a2ui-core>=0.9.0,<0.10.0` | `python/a2ui_agent/pyproject.toml` |
| Basic Catalog | `catalogs/basic/v1/catalog.json` | — |

### 2.2 확인된 사실
- **Agent SDK 언어: Python, TypeScript, Dart.** C#/.NET SDK 없음. (Swift/Kotlin은 Renderer 측)
- **HTTP 서버 미제공:** SDK 소스(`python/a2ui_core/src`, `python/a2ui_agent/src`, `python/a2ui_agent_experimental/src`, `typescript/agents/a2ui_agent/src`, `typescript/core/web_core/src`)에 fastapi/uvicorn/starlette/express/http.createServer 사용 없음. SDK는 프레임워크 비의존이 원칙이며 `python/a2ui_agent/tests/test_framework_agnostic.py`로 강제.
- 공식 샘플은 A2A로 노출: `samples/agent/adk/restaurant_finder/__main__.py`(`A2AStarletteApplication`), `samples/agent/node/restaurant_finder/src/index.ts`(`express` + `@a2a-js/sdk`).
- Transport: 프로토콜 문서상 transport-agnostic. 가이드(`docs/site/.../guides/client-integration.mdx`)가 HTTP, SSE, WebSocket, A2A, MCP를 명시.
- 메시지(v1.0) Agent→Renderer: `createSurface`(components, dataModel 포함 가능), `updateComponents`, `updateDataModel`, `deleteSurface`, `callRendererFunction`, `agentFunctionResponse`. Renderer→Agent: `action`, `error`, `callAgentFunction`, `rendererFunctionResponse`.
- Action: `event`(Agent로 전송, `name`/`context`/`userMessage`) vs `functionCall`(로컬 함수). `requiresUserActivation` 함수는 사용자 제스처에서만 실행.
- 데이터 바인딩: `{"@path": "/..."}`, 양방향 바인딩, collection scope 상대경로, `sendDataModel`로 데이터 모델 동봉.
- Inference format: Express(`<a2ui>`, 기본), Direct JSON(`<a2ui-json>`), 커스텀(`InferenceFormatFactory`). Elemental/Atom은 Python experimental. Express와 Direct JSON 모두 스트리밍 파싱 지원(`open_stream`).
- 검증: `RendererState`(Agent 측 렌더러 미러, 메시지 누적 검증), `validate_payload`(무상태 검증, `A2uiValidationError`).
- Catalog Pruning: `ComponentPruningTransformer`, `FunctionPruningTransformer` (`src/a2ui/catalog_transformers/pruning.py`).
- Builder: Pydantic 기반 v1.0 컴포넌트 빌더, `flatten_component_tree` (`src/a2ui/builder`).
- Macro: `@macro`, `MacroExpander`.
- **런타임 수정(Repair) 루프 없음.** `python/a2ui_agent/src`, `typescript/agents/a2ui_agent/src`에 repair/retry/feedback 구현 없음(macro expander 내부 단어 일치만 존재).
- eval(`eval/`): Inspect AI 기반, Stage1 스키마/토폴로지 → Stage2 결정적 assertion → Stage3 LLM judge. `max_validation_retries`로 오류 메시지를 모델에 재전달(기본 0), Pass@1/Pass@k 기록. 데이터셋은 Transcrypt 암호화.
- 실험 패키지 `a2ui-agent-experimental` (`a2ui.experimental.decision`, 언제든 변경/삭제 가능, 사용 시 UserWarning):
  - `cascade.DecisionCascadeRouter`: 계층 `TEXT_ONLY`, `TEMPLATE`, `PRUNED_CATALOG`, `FULL_CATALOG`, `SANDBOX_APP`.
  - `binder.ToolPointerBinder`: 도구 출력 포인터를 템플릿·macro에 바인딩.
  - `CatalogDecisionGraph`: catalog 스키마에서 유도한 컴포넌트 그래프.
  - `semantic_types`: email/phone/URL/date 등 **값 형태** 분류(업무 의미 아님).
  - `gated`, `prose`, `rpc`(서버측 predicate, rate limit).
- Basic Catalog 컴포넌트: AudioPlayer, Button, Card, CheckBox, ChoicePicker, Column, DateTimeInput, Divider, Icon, Image, List, Modal, Row, Slider, Tabs, Text, TextField, Video.
  - **`Video`는 `url`, `posterUrl`, `weight`만 지원.** 구간(start/end), 재생 위치 바인딩 없음 → 커스텀 VideoPlayer 필요.
- TS SDK 알려진 제약(`typescript/agents/a2ui_agent/KNOWN_GAPS.md`): Express 숫자 포맷 일치에 Node 21+ 필요(저장소는 Node 22), 일부 blueprint conformance suite 미실행, compile 경계에서 truncation 신호(`is_final`) 손실.

### 2.3 미확인 사항
- `catalog_definition.json`이 컴포넌트 정의에 임의 확장 키(예: `x-semantic`)를 허용하는지 → 확인 전까지 의미 메타데이터는 별도 파일로 관리.
- `a2ui-agent-sdk` PyPI 배포 버전과 저장소 commit의 대응 관계.
- React 렌더러의 커스텀 컴포넌트 등록 API 세부(가이드 `defining-a-catalog.mdx` 정독 필요).

## 3. SentrySearch

### 3.1 버전
- `pyproject.toml`: `version = "0.1.0"`, `requires-python = ">=3.11,<3.13"`.
- 의존성: click, python-dotenv, chromadb, google-genai, imageio-ffmpeg, protobuf. extras: `local`(torch, transformers≥5.4 등), `local-quantized`(+bitsandbytes, CUDA 전용), `mlx`(Apple Silicon 전용), `qwen-cloud`, `litellm`, `tesla`.

### 3.2 확인된 사실
- **HTTP API 없음.** 패키지 전체에 fastapi/uvicorn/flask/http.server/aiohttp/grpc 사용 없음. 진입점은 Click CLI(`sentrysearch = sentrysearch.cli:cli`).
- CLI `search`: `-n`, `--trim/--no-trim`(기본 trim), `--save-top`, `--threshold`(기본 0.41, mlx 0.35), `--backend`, `--model` 등. **JSON 출력 옵션 없음**(`stats --json`만 존재).
- 부수효과 파일: `~/.sentrysearch/last_search.json`, `last_clip.json`, `dlq.json`.
- 모듈 API:
  - `search.search_footage(query, store, n_results=5, verbose=False, dedupe_threshold=None) -> list[dict]`
  - `search.search_footage_by_image(image_path, store, ...)`
  - 반환 항목: `{source_file, start_time, end_time, similarity_score}`, 점수 내림차순.
  - `store.SentryStore(db_path=None, backend="gemini", model=None, collection_name=None)`, ChromaDB `PersistentClient`, cosine.
  - `store.detect_index`, `store.get_all_stats`, `store.BackendMismatchError`.
  - `highlights.rank_highlights`, `trimmer.trim_clip`, `trimmer.trim_top_results`.
- **모델 생명주기:** `embedder.get_embedder(backend="gemini", **kwargs)`는 모듈 전역 `_current_embedder` 싱글톤. `reset_embedder()`로 초기화. CLI `shell` docstring: local backend는 `search` 호출마다 모델을 재로딩하므로 shell이 모델을 유지한다고 명시.
- **위험:** `embed_query()`/`embed_image()`는 인자 없이 `get_embedder()` 호출 → 미초기화 상태면 기본값 `gemini`(외부 API) 생성.
- **인덱스 분리:** collection 이름이 backend·model별(`dashcam_chunks`, `dashcam_chunks_local_<model>`, `dashcam_chunks_mlx_<model>` 등). 백엔드 간 임베딩 호환 불가.
- 디바이스: local backend는 cuda → mps → cpu 순 자동 선택. 4-bit 양자화는 CUDA(bitsandbytes)만.
- MLX backend: 기본 모델 `arthurcollet/Qwen3-VL-Embedding-2B-mlx-4bit`(약 1.8GB, 첫 사용 시 다운로드), rerank 미지원. README의 측정치(동일 112 clip/34 query, top-1 0.47 vs local 0.44, 클립당 1.2s vs 2.5s)는 **upstream 측정값이며 본 프로젝트 측정이 아님**.

### 3.3 미확인 사항
- Linux에 설치된 SentrySearch의 commit, backend, 인덱스 위치, 사내 래퍼 존재 여부.
- local backend 모델 로딩 시간(본 환경 미측정).
- `get_embedder` 및 torch 모델의 스레드 안전성(문서화되지 않음 → 직렬화로 회피).

### 3.4 모델 설정 관련 (추가 확인, 2026-12-14)
- `embedder.resolve_backend`: backend 명시가 우선이고, 없으면 `model`이 있을 때 local, `dashscope_model`이 있을 때 qwen-cloud, 그 외에는 **gemini**.
- `embedder.resolve_model`: local은 `detect_default_model()`로 하드웨어에 따라 자동 선택(NVIDIA·대용량 Mac은 qwen8b, 그 외 qwen2b)하고 `normalize_model_key`를 거친다. mlx는 `resolve_model_ref`를 거친다.
- local: `MODEL_ALIASES = {qwen8b: Qwen/Qwen3-VL-Embedding-8B, qwen2b: Qwen/Qwen3-VL-Embedding-2B}`. 그 외 문자열은 `from_pretrained`에 그대로 전달되므로 HF ID나 로컬 경로를 쓸 수 있다. `trust_remote_code=True`. device는 cuda → mps → cpu 자동이고, 명시 지정 인자는 없다. 4-bit 양자화는 CUDA(bitsandbytes)에서만 되고, None이면 VRAM에 따라 자동 결정된다.
- mlx: 모델 기본값은 `SENTRYSEARCH_MLX_MODEL` 환경변수, 없으면 `arthurcollet/Qwen3-VL-Embedding-2B-mlx-4bit`. 로컬 디렉터리 경로를 지원한다.
- litellm: `LITELLM_PROXY_API_BASE`가 설정되면 프록시의 OpenAI 형식 `/embeddings`로 영상 청크를 `data:video/mp4;base64,...`로 전송한다.
- 인덱스 호환: collection 메타데이터 `embedding_backend`, `embedding_model`. `SentryStore.check_backend`는 **backend만** 비교한다(모델은 비교하지 않으므로 `get_model()`로 별도 비교 필요). dimensions·quantize는 메타데이터에 없다. CLI index 경로에서 768 차원 불일치를 오류로 보고한다(`cli.py`).

## 4. vLLM (docs, commit `42dfe1d`)
- OpenAI 호환 API: `/v1/completions`, `/v1/chat/completions`, `/v1/chat/completions/batch`, `/v1/responses`, `/v1/embeddings`(embedding 모델 한정), audio. 모르는 모델이면 404 `NotFoundError`.
- Structured outputs(`docs/features/structured_outputs.md`): `response_format: json_schema` 또는 `extra_body.structured_outputs`의 `json`/`regex`/`choice`/`grammar`(EBNF)/`structural_tag`. 백엔드는 `auto`(기본), `xgrammar`, `guidance`이고 `--structured-outputs-config.backend`로 지정한다. 구 `guided_*` 필드는 v0.12.0에서 제거되었다. regex는 Rust 문법이다.
- 서버는 기본적으로 HF `generation_config.json`의 sampling 기본값을 적용한다. `--generation-config vllm`으로 해제한다.
- 재현성(`docs/usage/reproducibility.md`): V1의 `seed` 기본값은 0이다.
- 사용 통계 수집 opt-out: `VLLM_NO_USAGE_STATS=1`, `DO_NOT_TRACK=1`.
- Apple Silicon: 커뮤니티 플러그인 vLLM-Metal(MLX 기반)뿐이다.
- `--api-key`는 `/v1` 엔드포인트만 보호한다(보안 문서 참조).
- 미확인: 서버 버전 조회 엔드포인트, Qwen3-VL-Embedding의 영상 입력 지원.

## 5. Ollama (docs, commit `6c4c2f5`)
- OpenAI 호환 `/v1/chat/completions`: streaming, JSON mode, vision(base64), tools, `response_format`, `seed`, `temperature`, `top_p`, `max_tokens`를 지원한다. `tool_choice`, `logit_bias`, `n`, logprobs는 미지원이다. **`json_schema` 타입 지원은 문서에 명시되지 않음.**
- 네이티브 API의 구조화 출력: `format`에 JSON Schema를 지정한다(`docs/capabilities/structured-outputs.mdx`).
- **로컬 API로 cloud 모델을 실행할 수 있다**(`docs/cloud.mdx`). 차단하려면 `OLLAMA_NO_CLOUD=1` 또는 설정 `disable_ollama_cloud: true`를 쓴다(`docs/faq.mdx`). cloud 모델은 structured outputs를 지원하지 않는다.
- `OLLAMA_HOST`(기본 127.0.0.1:11434), `OLLAMA_MODELS`(모델 저장 경로).

## 6. 개발 환경 (MacBook, 2026-12-14)
arm64, macOS 15.4.1, RAM 16GB, Node 20.5.1, npm 9.8.0, .NET SDK 7.0.101, Python 3.13.2, git 2.39.3. 미설치: uv, pnpm, docker, gh.
