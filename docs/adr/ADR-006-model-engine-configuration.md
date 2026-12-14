# ADR-006: AI 모델·추론 엔진을 외부 설정으로 교체

- 상태: 승인 (2026-12-14)
- 근거 소스: SentrySearch `526c9d0`, vLLM docs `42dfe1d`, Ollama docs `6c4c2f5` ([references](../references/source-analysis-2026-12-14.md))

## 배경
- 지금은 개인 작업이라 공개 모델·공개 영상을 쓴다. 완성 후에는 사내 시스템(로컬 AI 모델, 내부 영상)으로 옮기며, 이때 코드 수정 없이 설정 교체만으로 전환되어야 한다.
- 생성형 LLM(a2ui-service)과 영상 임베딩 모델(sentrysearch-service)은 수명주기, 교체 비용, 인덱스 의존성이 서로 다르다.

## 공식 소스로 확인한 지원 범위
| 엔진 | 연동 방식 | 구조화 출력 | 비고 |
|---|---|---|---|
| vLLM | OpenAI 호환 `/v1/chat/completions` | `response_format: json_schema`, `extra_body.structured_outputs`(json/regex/choice/grammar/structural_tag), 백엔드 xgrammar/guidance | 서버가 HF `generation_config.json` 기본값을 적용함(`--generation-config vllm`으로 해제). V1은 seed 기본값 0. 사용 통계 수집은 `VLLM_NO_USAGE_STATS=1`로 차단. macOS는 커뮤니티 플러그인 vLLM-Metal만 있음 |
| Ollama | OpenAI 호환 `/v1/chat/completions` 및 네이티브 `/api/chat` | 네이티브 `format`에 JSON Schema 지정(문서 명시). OpenAI 호환에는 "JSON mode"와 `response_format`만 명시되고 `json_schema` 지원은 문서에 없음 | **로컬 API로 cloud 모델 실행 가능** → `OLLAMA_NO_CLOUD=1` 또는 `disable_ollama_cloud`로 차단. cloud 모델은 structured outputs 미지원 |
| SentrySearch `local` | in-process (transformers) | — | `--model`에 별칭(qwen8b/qwen2b), HF ID, 로컬 경로 사용 가능(`from_pretrained`). device는 cuda→mps→cpu 자동 선택이고 명시 지정 API는 없음(`CUDA_VISIBLE_DEVICES`로만 제어). 로딩 시 `trust_remote_code=True` |
| SentrySearch `mlx` | in-process (mlx-vlm) | — | 모델 = HF ID 또는 로컬 디렉터리, 환경변수 `SENTRYSEARCH_MLX_MODEL`. Apple Silicon 전용 |
| SentrySearch `litellm` | 프록시 모드: OpenAI 형식 `/embeddings`에 영상을 data URI로 전송 | — | 사내 임베딩 게이트웨이를 재사용할 수 있는 유일한 경로. 대상 서버가 영상 data URI를 받는지는 미확인 |
| SentrySearch `gemini`, `qwen-cloud` | 외부 API | — | 사내 전환 시 사용 불가 |

## 결정
1. **설정 분리**
   - LLM 설정과 임베딩 설정은 별도 파일로 둔다: `config/llm/*.yaml`, `config/embedding/*.yaml`.
   - 활성 설정은 환경변수 `LLM_PROFILE`, `EMBEDDING_PROFILE`로 고른다.
   - 코드에는 모델명, 경로, 주소, 추론 파라미터 기본값을 두지 않는다.
2. **LLM Provider**
   - `mock`, `openai_compatible`(vLLM 및 기타 OpenAI 호환 서버), `ollama` 세 가지를 둔다.
   - 구조화 출력 방식은 설정의 `structuredOutput.mode`로 고른다.
     - `json_schema`: OpenAI 호환 `response_format`
     - `vllm_structured_outputs`: `extra_body`
     - `ollama_format`: 네이티브 `format`
     - `none`: 프롬프트로만 지시하고 사후 검증
   - Ollama의 구조화 출력은 문서로 확인된 네이티브 API를 쓴다.
3. **서버 운용 모드**
   - LLM 서버는 `external`(기존 서버 재사용)과 `managed`(프로젝트 스크립트로 직접 기동) 두 모드를 둔다. a2ui-service 쪽 차이는 `baseUrl` 하나뿐이다.
   - 임베딩은 기본이 sentrysearch-service 내부 실행이다. 기존 임베딩 서버를 재사용하는 경로는 SentrySearch `litellm` 프록시 모드뿐이며, 검증 전까지는 후보로만 둔다.
4. **외부 AI API 차단 정책**
   - `aiEgressPolicy`에 따라 허용 범위를 정한다.
     - `local-only`(사내 전환 시 기본): loopback과 명시된 사내 호스트만
     - `allowlist`: 명시 목록만
     - `public`: 현재 개인 개발 단계에서 명시할 때만
   - backend 이름이 아니라 **실제 접속 주소의 허용 목록**으로 판정한다. 예를 들어 사내 게이트웨이를 쓰는 litellm은 허용된다.
5. **묵시적 Fallback 금지**
   - Provider 팩토리에는 기본값과 대체 체인이 없다. 설정이 없거나 검증에 실패하면 기동을 실패시킨다.
   - 런타임 오류는 오류로 보고하고 다른 Provider로 우회하지 않는다.
6. **기동 시 검증** (fail-fast, 결과는 `/v1/info`에 노출)
   - LLM: 설정 스키마 → 접속 주소 정책 → 모델 존재 확인(OpenAI 호환 `/v1/models`, Ollama `/api/show`) → cloud 모델 거부 → 구조화 출력 smoke 요청 1회 → 서버 버전 기록
   - 임베딩: 설정 스키마 → 접속 정책 → 기대 device 가용성 → 모델 명시 초기화 → 인덱스 manifest 일치 → SentrySearch collection 메타데이터(`get_backend`, `get_model`) 일치 → warmup 쿼리(차원 불일치도 여기서 검출)
7. **인덱스 호환성**
   - SentrySearch collection 이름은 backend+model만 반영하고 dimensions, quantize, 청크 설정은 반영하지 않는다.
   - 따라서 인덱스 디렉터리마다 자체 `index-manifest.json`(backend, model, 모델 지문, dimensions, quantize, chunk/overlap, preprocess, SentrySearch commit)을 두고 기동 시 대조한다.
8. **재현성 기록**
   - 서비스가 보고하는 모델 식별 정보(이름, 리비전/지문, 서버 버전, 실제 적용된 추론 옵션)를 벤치마크 실행 manifest에 저장한다.
   - vLLM은 `generation_config.json` 기본값이 섞이지 않도록, 사용하는 sampling 파라미터를 요청마다 전부 명시한다.

## 결과
- 사내 전환 작업은 설정 파일 추가, 재인덱싱, 기동 검증 통과 확인으로 끝난다.
- Ollama cloud, SentrySearch의 gemini 기본값, litellm 외부 경유라는 세 가지 묵시적 외부 호출 경로를 설정 검증과 기동 가드로 막는다.
- 미확인 사항:
  - Ollama OpenAI 호환 `json_schema` 지원 여부
  - Ollama cloud 모델이 `/api/tags`, `/api/show`에서 어떻게 식별되는지
  - vLLM `/version` 엔드포인트
  - vLLM `/v1/embeddings`가 Qwen3-VL-Embedding에 영상 입력을 받는지
  - 이 네 가지는 단계 3·4에서 실측한 뒤 이 ADR을 갱신한다.
