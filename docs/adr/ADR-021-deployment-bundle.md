# ADR-021: 배포 묶음과 설정 화면 (Linux 실행)

- 상태: 제안 (2026-12-18). macOS 묶음으로 전체 흐름 실측, Linux 묶음은 빌드만 확인
- 관련: ADR-002(SentrySearch 연동), ADR-006(모델 설정), ADR-009(패키지 미디어 엔진), ADR-010(local-ai), DEPLOYMENT §13

## 배경
- 사용자 요구(2026-12-18): Linux에서 모델 경로와 영상 폴더만 지정하면 써 볼 수 있는 실행 형태. 경로 설정은 첫 화면 전에 별도 화면으로 받는다.
- 확인된 사실(사용자 답변): Linux는 x86_64 + NVIDIA GPU, 인터넷 다운로드 가능, 로컬 Qwen LLM 모델이 있음(경로 미확인). A2UI·SentrySearch 저장소도 받아져 있음.
- 그때까지의 상태:
  - 실행에 .NET SDK, Node, pnpm, uv가 필요한 개발 스크립트(`scripts/run-profile.sh`)뿐이었다.
  - OpenAI 호환(vLLM) LLM 어댑터가 없었다(단계 4 예정). sentrysearch-service는 `mlx` backend만 허용했다.

## 대안
| 대안 | 장점 | 단점 |
|---|---|---|
| A. 완전 오프라인 묶음(모든 wheel 포함) | 인터넷 불필요 | torch CUDA 포함 수 GB, macOS에서 교차 빌드한 wheel 조합을 실행 전에 검증할 수 없음 |
| B. 앱 묶음 + 첫 실행 때 잠금 파일 기준 설치 | 수십 MB, 대상 장비에서 해석·설치하므로 플랫폼 wheel이 정확함 | 첫 실행에 인터넷 필요 |
| C. Docker 이미지 | 격리 | Docker·GPU 런타임 사용 가능 여부 미확인(DEPLOYMENT §11) |
| D. 기존 Linux SentrySearch 환경 재사용 | 다운로드 감소 | 설치 위치·commit 미확인, 기존 환경 변경 금지 규칙과 충돌 위험 |

## 결정: B
### 1. 묶음 구성 (`scripts/package.sh <linux-x86_64|darwin-arm64>`)
- 미리 빌드해 넣는 것:
  - Harness: `dotnet publish` self-contained 단일 실행 파일. 대상 장비에 .NET이 필요 없다.
  - Renderer 빌드(`web/`): Harness가 같은 origin으로 제공한다(`Frontend:StaticRoot`). 설정이 없으면 개발 모드처럼 아무것도 제공하지 않는다.
- 소스와 잠금 파일로 넣는 것: Python 서비스 3개의 소스와 `uv.lock`.
- 첫 실행 때 받는 것:
  - uv(버전 고정, `bundle.json`의 `uvVersion`)
  - Python 3.12(uv managed)
  - 서비스 가상환경: `uv sync --frozen --no-dev`
- 위 세 가지는 모두 묶음의 `.tools/` 아래에만 설치한다. 시스템과 기존 SentrySearch·vLLM 환경은 바꾸지 않는다.
- 넣지 않는 것: 모델 가중치, 영상, 인덱스, DB(CLAUDE.md §6).

### 1.1 저장소에서 바로 실행 (2026-12-18 추가)
- 사용자 요구: GitHub에서 클론한 뒤 설정만 조금 해서 실행.
- 저장소 루트의 `poc`는 다음 순서로 동작한다.
  1. 빌드 도구(.NET SDK `global.json` 버전, Node.js 22, pnpm, uv)가 시스템에 없으면 `.tools/`에만 받는다.
  2. `scripts/package.sh <대상> --out .tools/app`으로 묶음을 만든다.
  3. 묶음의 실행기를 `POC_HOME=<저장소>`로 실행한다.
- 커밋과 작업 트리가 같으면 다시 빌드하지 않는다.
- 확인 범위: macOS에서 새 클론과 최소 PATH(Node·pnpm 없음)로 확인했다. 도구 설치 → 빌드 → 설정 화면까지 동작한다.
  - Linux와 .NET SDK 내려받기 경로는 아직 실행해 보지 않았다.

### 2. 실행기와 설정 화면 (`deploy/poc`, `deploy/launcher/poc_launcher.py`)
- 실행기는 표준 라이브러리만 쓴다. 설치 전에 설정 화면이 떠야 하기 때문이다.
- 사용자 설정은 `poc.toml` 하나에 둔다. 모든 키가 필수이고 처음 값은 `poc.example.toml`에서 온다. 코드에는 기본값을 두지 않는다(ADR-006).
- `./poc start`는 설정이 없거나 검사에 실패하면 설정 화면부터 띄운다.
  - 설정 화면은 영상 폴더, 데이터 폴더, 임베딩 모델 폴더, LLM(서버 주소+모델, 또는 모델 폴더+vllm 실행 파일)을 받는다.
  - 서버에서 검사한다: 영상 수, `config.json`과 모델 종류, `/v1/models` 목록, 포트, 쓰기 권한, 여유 공간.
- 저장 후 진행 순서: 설치 → 수집(ADR-009) → 인덱싱 → 내부 서비스 기동. 진행 상황은 같은 화면에 보여 준다.
- 내부 서비스가 준비되면 설정 서버를 내리고 같은 포트에 Harness를 띄운다. 화면은 `/health/ready`를 기다렸다가 검색 화면으로 넘어간다.
- 설정 화면은 서버의 경로를 검사하는 관리자 화면이다.
  - 터미널에 출력되는 일회용 토큰이 있어야 API를 쓸 수 있다.
  - 앱이 기동하면 사라진다.
  - 앱 실행 중에는 브라우저에 영상 경로를 노출하지 않는다(CLAUDE.md §2.3).
- 생성 설정:
  - 실행기가 `poc.toml`에서 서비스 설정(`generated/embedding.yaml`, `llm.yaml`)을 만든다. JSON이며 YAML로도 읽힌다.
  - AI 접속 정책은 `local-only`다. LLM 주소가 IP가 아닌 사내 호스트 이름이면 그 이름만 `AI_ALLOWED_HOSTS`에 명시한다.
- 표시 제목은 파일 이름이다. 사내 영상에는 제목 메타데이터가 없기 때문이다(`generated/titles.json`).
- Harness 프로파일: Linux 묶음은 `gpu`(mock 감지 시 기동 실패), macOS 묶음은 `local-ai`.

### 3. OpenAI 호환 LLM 어댑터 (`a2ui-service/adapters/llm/openai_compatible.py`)
- 사용하는 API는 `/v1/models`, `/v1/chat/completions` 두 개다. openai SDK 없이 표준 HTTP로 호출한다.
- 기동할 때 `/v1/models`에 설정한 모델이 있는지 확인한다. 없으면 기동 실패다.
- 샘플링 파라미터(temperature, top_p, max_tokens, seed)는 요청마다 전부 명시한다.
- 구조화 출력은 두 방식 중 하나다: `response_format.json_schema`, 또는 vLLM의 `structured_outputs.json`.
- 새 필수 설정 두 가지(null 허용):
  - `chatTemplateKwargs`: Qwen3의 `enable_thinking`을 서버 기본값에 맡기지 않는다.
  - `startupTimeoutSec`
- `serverMode=managed`:
  - PATH의 `vllm`으로 `vllm serve <modelPath> --host --port --served-model-name <model> <args>`를 실행하고, 종료할 때 정리한다.
  - 그 주소에 이미 서버가 있으면 기동 실패다.
  - 실행기는 설정한 `vllm` 실행 파일의 폴더를 PATH 앞에 둔다. 기존 vLLM 설치를 쓰되 바꾸지는 않는다.

### 4. SentrySearch `local`(CUDA) backend
- `cuda` extra를 추가했다: Linux x86_64에서 `sentrysearch[local]`. 잠금 결과는 torch 2.6.0(PyPI Linux wheel, CUDA 12.4 런타임 포함)과 transformers 5.27.1이다.
- SentrySearch(526c9d0)의 `local` extra 안에 충돌이 있다: `torchvision<0.22`(torch 2.6)와 `torchcodec>=0.6`(torch 2.8+ ABI)을 함께 요구한다.
  - `torchcodec==0.2.1`(torch 2.6용)로 override했다.
  - `FORCE_QWENVL_VIDEO_READER=torchvision`으로 영상 디코더를 명시했다.
- `local` extra는 `av<19`를 요구한다. 그래서 PyAV는 Linux 18.1.1, macOS 19.1.0(기존 검증)으로 나눴다.
- `expectedDevice`는 선택값이 아니라 검증 조건이다.
  - 실제 장치(cuda → mps → cpu 순으로 판정)가 다르면 기동과 인덱싱을 실패시킨다.
  - 실제 장치는 `/v1/info.device`로 보고한다.
- `quantize`(auto/true/false)를 `get_embedder`로 전달한다.

## 결과
- macOS 묶음으로 처음부터 끝까지 실행해 확인했다(2026-12-18, 측정 결과는 PLAN).
  - 대상: 새 폴더, 공개 영상 7개, MLX, Ollama의 OpenAI 호환 `/v1`.
  - 과정: 설정 화면 입력 → 검사 → 설치 → 수집 → 인덱싱 → 검색 화면.
- Linux 묶음은 빌드와 내용물만 확인했다. 다음 항목은 Linux GPU 장비에서 확인해야 한다(단계 4):
  - [확인 필요] torch 2.6 + CUDA 12.4 wheel과 대상 장비 드라이버의 호환
  - [확인 필요] SentrySearch local backend 실제 임베딩과 qwen-vl-utils torchvision 디코딩
  - [확인 필요] 사내 vLLM 버전의 `response_format.json_schema`·`chat_template_kwargs` 지원
- 한계:
  - 첫 실행에 인터넷이 필요하다. 오프라인 장비가 생기면 대안 A를 다시 검토한다.
  - 수집 단계의 VP9 변환은 CPU로 하므로 영상이 많으면 오래 걸린다.
