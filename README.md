# SentrySearch × A2UI 영상 검색 프로토타입

자연어로 영상 속 장면을 찾고, 검색 목적과 결과에 맞춰 검토 화면을 구성하는 웹 애플리케이션입니다. 예를 들어 "바다와 모래사장이 보이는 장면을 찾아줘"라고 입력하면 해당 구간 목록과 재생기를 보여 줍니다. 여러 장면을 비교해 달라고 하면 썸네일 그리드와 점수 차트를 함께 구성합니다.

- 영상 검색: [SentrySearch](https://github.com/ssrajadh/sentrysearch) + Qwen3-VL-Embedding (영상 구간과 질문을 같은 벡터 공간에 임베딩)
- 화면 구성: [A2UI](https://github.com/a2ui-project/a2ui) Agent SDK + 생성형 LLM (OpenAI 호환 서버: vLLM, Ollama 등)
- 연구용 프로토타입입니다. 인증·권한 관리가 없으므로 신뢰할 수 있는 네트워크에서만 사용하세요.

## 구성

```text
브라우저 ─ REST/SSE ─▶ Harness (.NET) ── 세션·이력(SQLite), 영상 재생, 결과 화면 검증
                          ├─▶ a2ui-service (Python) ── LLM으로 질문 해석, A2UI 화면 조립·검증
                          └─▶ sentrysearch-service (Python) ── 질문 임베딩 → 영상 구간 검색(ChromaDB)
```

영상은 미리 **수집**(브라우저 재생본 생성)과 **인덱싱**(30초 구간 임베딩)을 거칩니다. 실행기가 두 단계를 자동으로 처리합니다.

## 요구 사항

| 항목 | 내용 |
|---|---|
| OS | Linux x86_64 + NVIDIA GPU (권장), 또는 macOS Apple Silicon |
| 명령 | `bash`, `curl`, `git`, `tar` |
| 인터넷 | 첫 실행 때 빌드 도구와 Python 3.12·파이썬 패키지를 받습니다 (Linux는 torch 포함 약 5GB) |
| 임베딩 모델 | Qwen3-VL-Embedding 모델 폴더 (`config.json` 포함). Linux: [Qwen/Qwen3-VL-Embedding-2B](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) 등, macOS: MLX 변환본 |
| 생성형 LLM | OpenAI 호환 서버(`/v1/models`, `/v1/chat/completions`). 또는 LLM 모델 폴더 + 설치된 `vllm` |
| 영상 | 영상 폴더 하나 (하위 폴더 포함). mp4, mov, mkv, webm, avi, ts 등 |

모델 가중치는 자동으로 내려받지 않습니다. 미리 받아 두고 경로를 지정합니다.

## 빠른 시작

### 1. 받아서 실행

```bash
git clone https://github.com/KRimwoo/PoC01.git
cd PoC01
./poc start
```

첫 실행 때 빌드 도구(.NET SDK, Node.js, pnpm, uv)가 없으면 저장소의 `.tools/` 폴더에만 내려받아 앱을 빌드합니다(몇 분). 시스템에는 아무것도 설치하지 않습니다. 이후 `git pull`로 코드가 바뀌면 다음 실행 때 다시 빌드합니다.

다른 PC의 브라우저에서 접속하려면 `./poc start --host 0.0.0.0`으로 실행합니다.

빌드된 실행 묶음(`scripts/package.sh`로 만든 `tar.gz`)을 받았다면 압축을 풀고 그 폴더에서 `./poc start`를 실행하면 됩니다. 빌드 도구가 필요 없습니다.

### 2. 설정 화면에서 경로 지정

터미널에 나온 `http://<호스트>:8080/?token=…` 주소를 브라우저로 엽니다.

| 항목 | 입력 |
|---|---|
| 영상 폴더 | 원본 영상이 있는 폴더 (읽기만 함) |
| 데이터 폴더 | 재생본·검색 인덱스·DB·로그를 저장할 폴더 (영상 폴더 밖) |
| 임베딩 모델 폴더 | Qwen3-VL-Embedding 폴더 |
| LLM | **서버에 연결**: 주소(예: `http://127.0.0.1:8000/v1`)와 모델 이름. "서버에서 모델 목록 가져오기"로 고를 수 있습니다<br>**직접 실행**: LLM 모델 폴더와 `vllm` 실행 파일 경로 |

**경로·연결 확인**을 누르면 영상 수, 모델 종류, LLM 연결 상태가 표시됩니다. **저장하고 시작**을 누르면 설치 → 수집 → 인덱싱 → 서비스 기동이 진행되고, 끝나면 검색 화면으로 넘어갑니다.

설정은 `poc.toml`(저장소 루트 또는 묶음 폴더)에 저장됩니다. 다음부터는 `./poc start`만 실행하면 설정 화면 없이 바로 시작합니다.

### 3. 검색

검색창에 질문을 입력합니다. 진행 단계(요청 분석 → 영상 검색 → 화면 구성)와 각 단계의 소요 시간·JSON을 볼 수 있습니다. 결과 구간을 누르면 해당 위치부터 재생합니다.

| 예시 질문 | 결과 |
|---|---|
| 바다와 모래사장이 가장 잘 보이는 장면을 찾아줘 | 유사도순 구간 목록과 재생기 |
| 물이 뿌려지는 장면을 모두 찾아서 유사도도 비교해 줘 | 썸네일 그리드와 점수 차트 |
| 전체 영상에서 평소와 다른 장면을 찾아줘 | 다른 구간과 차이가 큰 후보 (SentrySearch Highlights) |
| 두 번째 영상 보여줘 / 앞뒤 30초도 같이 보여줘 | 직전 결과 안에서 선택·확장 |

유사도 점수는 검출 확률이 아닙니다. 결과 수는 `topK`로 제한됩니다.

## 명령

| 명령 | 설명 |
|---|---|
| `./poc start` | 시작. 설정이 없거나 틀리면 설정 화면부터 |
| `./poc start --skip-index` | 수집·인덱싱을 건너뛰고 시작 |
| `./poc setup` | 설정 화면 다시 열기 |
| `./poc stop` | 이 앱이 띄운 프로세스(설정 화면, 서비스, 직접 실행한 vLLM)를 모두 끄고 포트를 비웁니다. 다른 프로그램은 건드리지 않습니다 |
| `./poc check` | 설정만 검사 |
| `./poc index [--rebuild]` | 수집·인덱싱만. 임베딩 모델이나 구간 설정을 바꿨다면 `--rebuild` |

종료는 `Ctrl-C`입니다. 실행기가 띄운 프로세스만 정리합니다. 새 영상은 시작할 때 추가로 수집·인덱싱됩니다.

## 설정 (`poc.toml`)

설정 화면에서 바꾸거나 파일을 직접 고칩니다. 모든 키가 필요합니다. 처음 값은 `poc.example.toml`에서 옵니다.

| 섹션 | 주요 키 | 설명 |
|---|---|---|
| `[server]` | `host`, `port` | 브라우저 접속 주소. 내부 서비스 포트(`search_service_port`, `ui_service_port`)는 127.0.0.1에서만 열립니다 |
| `[paths]` | `video_root`, `data_dir` | 영상 폴더, 데이터 폴더 |
| `[embedding]` | `model_dir`, `device`, `cuda_visible_devices`, `quantize` | `device`는 검증 조건입니다. `cuda`로 두면 GPU를 못 찾을 때 시작하지 않습니다 |
| `[embedding]` | `dimensions`, `chunk_duration_sec`, `overlap_sec`, `target_height`, `target_fps`, `skip_still` | 바꾸면 `./poc index --rebuild`가 필요합니다 |
| `[llm]` | `mode`, `base_url`, `model`, `api_key_env` | `mode = "external"`: 실행 중인 서버. `api_key_env`는 키를 담은 **환경변수 이름**입니다 |
| `[llm]` | `model_dir`, `vllm_executable`, `vllm_args`, `startup_timeout_sec` | `mode = "managed"`일 때만. 지정한 `vllm`으로 `vllm serve`를 실행합니다 |
| `[llm]` | `structured_output`, `disable_thinking`, `temperature`, `top_p`, `max_tokens`, `seed`, `request_timeout_sec` | `structured_output`: `json_schema`(OpenAI 형식) 또는 `vllm_structured_outputs`. `disable_thinking`: Qwen3 사고 출력 끄기 |
| `[ui]` | `compose_strategy` | 결과 화면 구성 방식. `adaptive`(기본), `dynamic`, `baseline`, `fallback_only` |

**LLM 서버 예시**
- vLLM: `vllm serve /models/Qwen3-4B --served-model-name qwen3-4b --port 8000` → `base_url = "http://127.0.0.1:8000/v1"`, `model = "qwen3-4b"`
- Ollama: `base_url = "http://127.0.0.1:11434/v1"`. 단, Ollama의 OpenAI 호환 API는 `disable_thinking`을 무시합니다(0.40.22에서 확인). `qwen3:4b`처럼 사고 출력을 하는 모델은 응답마다 사고 토큰을 길게 생성해 요청 분석이 시간 제한(`request_timeout_sec`)을 넘깁니다. Ollama에서는 사고 출력이 없는 모델을 쓰거나 vLLM을 쓰세요.
- 외부 AI API로는 접속하지 않습니다. LLM 주소는 로컬 주소, 사설 IP, 또는 지정한 호스트 이름만 허용됩니다.

## 데이터 폴더

| 경로 | 내용 |
|---|---|
| `media-work/` | 브라우저 재생본(VP9 WebM)과 인덱스용 사본 |
| `index/` | 검색 인덱스(ChromaDB)와 인덱스 조건(`index-manifest.json`) |
| `harness.db` | 검색 이력 |
| `logs/` | `install.log`, `ingest.log`, `index.log`, 서비스별 로그 |
| `generated/` | `poc.toml`로 만든 서비스 설정, 표시 제목(파일 이름) |

첫 실행에서 오래 걸리는 단계는 세 가지입니다.
- 패키지 설치
- 수집: 브라우저에서 바로 재생할 수 없는 영상의 VP9 변환(CPU)
- 인덱싱: 구간별 GPU 임베딩

## 문제 해결

| 증상 | 확인 |
|---|---|
| 시작 중 실패 | 설정 화면 또는 터미널의 오류와 데이터 폴더 `logs/`의 해당 로그 |
| `expectedDevice=cuda인데 실제 장치는 cpu` | torch가 GPU를 찾지 못했습니다. `nvidia-smi`와 드라이버(CUDA 12.4 런타임 지원)를 확인 |
| `서버에 모델이 없다` | LLM 모델 이름을 `<base_url>/models`에 나오는 이름과 같게 |
| `인덱스와 현재 설정이 다르다` | 임베딩 모델·구간 설정을 바꿨으면 `./poc index --rebuild` |
| "요청을 해석하지 못했습니다" | `logs/a2ui-service.log`. LLM 응답 시간 제한, 구조화 출력 지원 여부 |
| 포트 사용 중 | `poc.toml`의 포트를 바꾸거나 기존 프로세스를 종료 |

## 개발

개발·테스트 명령은 .NET SDK 10, Node.js 22, pnpm, uv가 설치된 환경에서 실행합니다(`./poc`는 사용자용 실행 경로입니다).

```bash
scripts/setup.sh                       # 의존성 설치
scripts/verify.sh                      # 빌드·린트·타입 검사·테스트·계약 검사
scripts/run-profile.sh mock            # 모델 없이 Mock으로 실행 (공개 영상 준비 필요: DEPLOYMENT §7)
scripts/package.sh linux-x86_64        # 실행 묶음 → dist/  (macOS용: darwin-arm64)
```

- 프로파일(`mock`, `local-ai`, `gpu`)과 서비스별 설정 파일: [DEPLOYMENT](docs/DEPLOYMENT.md)
- 개발 규칙: [CLAUDE.md](CLAUDE.md)
- 실험 기능(비행 기록 연결, 영상 움직임 추정, 세부 구간 재검증, 품질 비교)은 추가 데이터가 필요합니다. [ADR-013](docs/adr/ADR-013-flight-series.md)~[ADR-020](docs/adr/ADR-020-quality-search.md)을 참고하세요.

## 문서

- [아키텍처](docs/ARCHITECTURE.md) · [API 계약](docs/CONTRACTS.md) · [배포](docs/DEPLOYMENT.md) · [설계 결정(ADR)](docs/adr/)
- [유스케이스](docs/USE_CASES.md) · [화면 시나리오](docs/SCREEN_SCENARIOS.md) · [연구 계획](docs/RESEARCH.md) · [성능 평가](docs/BENCHMARK.md) · [진행 상황](docs/PLAN.md)

## 라이선스와 자료

저장소에는 영상, 모델 가중치, 인덱스를 포함하지 않습니다. 테스트에 쓰는 공개 영상의 출처와 라이선스는 [datasets/public/manifest.yaml](datasets/public/manifest.yaml)에 기록되어 있습니다.
