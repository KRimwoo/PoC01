# ADR-010: local-ai 프로파일의 실제 Provider (SentrySearch MLX, Ollama)

- 상태: 승인 (사용자 설치 승인 2026-12-14, 단계 3 구현)
- 관련: ADR-002(SentrySearch 연동), ADR-005(Mock/Real 계약), ADR-006(모델·엔진 외부 설정), ADR-009(수집), `docs/references/sentrysearch-usage-2026-12-14.md`

## 배경
단계 3 목표는 macOS에서 실제 모델로 UC01을 끝까지 실행하는 것이다. 사용 중 확인한 사실(참고 문서 §3):
- SentrySearch CLI는 DB 경로를 지정할 수 없고 `~/.sentrysearch/.env`를 읽는다.
- `mlx` extra 범위 안의 mlx-vlm 0.8.4에서 모델 로딩이 실패한다.
- SentrySearch는 PATH의 ffmpeg를 먼저 쓴다.
- mlx-vlm이 끌어오는 OpenCV와 PyAV가 각자 FFmpeg 라이브러리를 실어, 한 프로세스에서 둘 다 로드되면 클래스 중복 경고가 난다.

## 결정
### 1. SentrySearch 설치
- `services/sentrysearch-service`의 optional extra `mlx`로 설치한다. Apple Silicon macOS에서만 활성(`scripts/setup.sh`가 자동 선택).
- SentrySearch는 git commit `526c9d0`로 고정한다.
- `mlx==0.32.2`, `mlx-vlm==0.7.2`로 고정한다(upstream lock과 같은 버전, 로딩 확인).

### 2. 인덱싱은 서비스 CLI가 SentrySearch 모듈 함수로 한다
- 실행: `scripts/index-media.sh <profile> [--rebuild]`.
- 대상: 수집 manifest(ADR-009)의 인덱스용 파일만.
- 청크 설정(길이, overlap, 전처리, 정지 화면 건너뛰기)은 임베딩 설정 `chunking`으로 받는다.
- `dbPath`에 `index-manifest.json`을 쓴다. identity는 backend, 모델 이름·지문, 차원, quantize, chunking, SentrySearch commit이다. 수집 설정 지문과 항목 목록도 함께 남긴다.
- 같은 조건이면 이미 있는 청크를 재사용한다. 조건이 다르면 실패하고, `--rebuild`일 때만 지우고 다시 만든다.
- 수집 manifest에서 빠진 파일의 청크는 지운다.

### 3. 검색 Provider (`provider: sentrysearch`)
기동 순서는 다음과 같고, 하나라도 실패하면 기동 실패다. Mock으로 대체하지 않는다.
1. `prepare_environment`
   - 패키지 ffmpeg 링크를 PATH 맨 앞에 두고 `shutil.which`로 확인한다.
   - `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `HF_HUB_DISABLE_TELEMETRY`, `ANONYMIZED_TELEMETRY=False`를 설정한다.
2. 모델 확인: 로컬 디렉터리 절대 경로만 받는다. 별칭이나 원격 repo id는 거부한다(자동 다운로드 금지).
3. 인덱스 확인: `index-manifest.json` identity를 현재 설정과 비교한다. 수집 설정 지문과 항목 집합이 같은지도 본다.
4. 준비: 모델을 로딩하고 ChromaDB 컬렉션이 비어 있지 않은지 확인한 뒤 warmup 질의를 1회 실행한다.

검색 결과 처리:
- 검색 결과의 `source_file`(인덱스 사본 절대 경로)을 수집 manifest로 원본 `sourceRef`에 되돌린다.
- manifest에 없는 경로는 `BACKEND_ERROR`로 처리하고 다른 영상으로 대체하지 않는다.
- 마지막 청크의 끝 시각은 수집 시 측정한 영상 길이로 자른다.

이 어댑터가 허용하는 backend는 실제로 검증한 `mlx`뿐이다. `local`(CUDA)은 단계 4에서 Linux 환경을 확인한 뒤 추가한다.

### 4. 프로세스 분리
- 검색 서비스 프로세스는 PyAV를 import하지 않는다. 패키지 ffmpeg 경로 함수는 `adapters/packaged_ffmpeg.py`로 분리했다.
- import 규칙 테스트로 강제한다: `av`는 `media_tools.py`, `imageio_ffmpeg`는 `packaged_ffmpeg.py`, `sentrysearch`는 `sentrysearch_adapter.py`에서만 import한다.

### 5. 생성형 LLM: Ollama (`provider: ollama`)
- Ollama 고유 API `/api/chat`을 쓴다.
  - 구조화 출력은 `format`에 JSON Schema를 넣는다(intent 단계).
  - 샘플링(`temperature`, `top_p`, `num_predict`, `seed`)과 `think`를 요청마다 명시한다. `think`는 설정 필수 항목이다.
- `serverMode: managed`: a2ui-service가 `ollama serve`를 띄우고 종료 시 정리한다.
  - 환경변수는 설정 파일의 `managed.env`에서 받는다: `OLLAMA_NO_CLOUD=1`, `OLLAMA_HOST`, `OLLAMA_MODELS=~/.sentrysearchpoc/models/ollama`.
  - 그 주소에 이미 서버가 있으면 기동 실패다. 설정을 알 수 없는 서버에는 붙지 않는다.
- 모델이 서버에 없으면 기동 실패다. 자동 pull은 하지 않는다.
- 모델 `qwen3:4b`(Q4_K_M, 2.5 GB, Apache-2.0). 기록하는 식별 정보는 서버 버전과 모델 digest다.
- HTTP는 표준 라이브러리(urllib)를 스레드에서 호출한다. 새 런타임 의존성은 없다.
- 컨텍스트 길이 `contextLength`(num_ctx)는 필수 설정이다.
  - Ollama 기본값 4096에서는 결과 화면 프롬프트(6,587 토큰, 측정)가 **오류 없이 2,050 토큰으로 잘렸다**.
  - `maxTokens < contextLength`를 기동 시 검사한다.
  - 응답의 `prompt_eval_count + maxTokens > contextLength`이면 입력이 잘렸을 수 있으므로 LLM 오류로 처리한다. 캐시된 토큰은 세지 않을 수 있어 하한 검사다.

### 5.1 결과 화면 생성 방식은 프로파일 설정이다 (`VideoWorkflow:ComposeStrategy`)
- 값: `baseline`(LLM 생성 → SDK 검증 → 실패 시 템플릿, ADR-008) | `fallback_only`(검증된 템플릿만, LLM 호출 없음). 기본값 없음, 누락·잘못된 값은 Harness 기동 실패.
- mock·gpu: `baseline`. local-ai(이 Mac): 처음에는 `fallback_only`(LLM은 의도 추론에만)였다. 2026-12-15부터 `dynamic`(모델은 배치만 고르고 서버가 조립)이다. ADR-011 참고.
- 근거 (Apple M1 GPU 7코어, 16 GB, qwen3:4b Q4_K_M, 100% GPU, 각 1회 측정):

| 항목 | 값 |
|---|---|
| 의도 추론 (구조화 출력) | 5.6 s, 입력 112 / 출력 39 토큰 |
| 단순 생성 속도 | 13.2 토큰/s |
| 결과 화면 프롬프트 처리 | 6,587 토큰에 73.5 s (약 90 토큰/s) |
| 결과 화면 생성 1회 (결과 10건) | 476 s, 출력 3,000 토큰 상한에 도달, SDK 검증 실패 |
| `think: false`에서의 출력 | 사고 블록은 없지만 본문에 영어로 설계 과정을 길게 서술. "블록만 출력" 지시를 추가해도 같음 |
| JSON Schema 강제(`format`) | 출력이 `{"a2ui": "true"}`(12토큰)로 무의미 |

- 판단: 이 장비·모델로는 결과 화면 생성이 시간 안에 끝나지 않고 결과도 유효하지 않다. 매 요청 수 분을 기다린 뒤 템플릿으로 가는 것보다 처음부터 템플릿을 쓰는 것이 낫다. 화면에는 "기본 화면으로 표시"가 뜬다.
- 사내 환경 전환: vLLM과 더 큰 모델이면 프로파일에서 `baseline`으로 바꾼다(코드 변경 없음).
- 시간 예산: Harness `Services:A2uiTimeout`(180 s)이 a2ui-service의 LLM `requestMs × MaxComposeAttempts`보다 짧으면, a2ui-service가 템플릿으로 돌아가기 전에 Harness가 먼저 끊어 Generation 전체가 실패한다(첫 local-ai E2E에서 실제로 발생). `baseline`을 쓰는 프로파일은 `A2uiTimeout > requestMs × MaxComposeAttempts`로 맞춘다 [확인 필요: 기동 시 자동 검사 추가].


### 6. 실제 프로파일 E2E
- `scripts/e2e.sh local-ai`는 `frontend/e2e/real.spec.ts`를 실행한다. Mock 시나리오 E2E(`uc01.spec.ts`)와 분리한다.
- 확인하는 동작:
  - 실제 Provider로 실행 중인지
  - 자연어 검색 결과가 1건 이상인지
  - 선택한 결과가 실제로 재생되는지
  - Mock 시나리오 요청이 거부되는지
- 검색 순위·품질은 판정하지 않는다. 모델 의존 값이므로 질의 세트 평가(BENCHMARK)로 분리한다.

## 대안
- SentrySearch CLI subprocess로 인덱싱 (기각): DB 경로를 고정할 수 없고 `~/.sentrysearch/.env`를 읽는다.
- Ollama OpenAI 호환 엔드포인트 (보류): `think` 제어와 `format` JSON Schema를 고유 API로 확인했다. vLLM용 OpenAI 호환 어댑터는 단계 4에서 별도로 만든다.
- Homebrew 서비스(`brew services start ollama`) (기각): 시스템 상주 서비스가 되어 프로젝트 밖 설정·모델 위치를 쓴다.

## 결과
- 측정값과 사용상 주의점은 `docs/references/sentrysearch-usage-2026-12-14.md`에 둔다.
- [확인 필요] Ollama와 MLX 임베딩을 동시에 쓸 때 16 GB 메모리 여유와 지연(검색·생성 동시 실행 시).
- 실측 (2026-12-14): local-ai E2E 3/3 통과. 실제 검색 → 결과 화면 → 선택 구간 재생까지 브라우저 기준 7.6 s. 검색 측정값과 10개 질의 결과는 참고 문서 §4에 있다.
- [확인 필요] LLM 결과 화면 생성의 성공률·지연: 사내 vLLM 환경에서 `baseline`으로 측정한다(단계 4·5). 프롬프트 6,587 토큰 중 대부분이 SDK의 catalog·DSL 설명이므로, catalog pruning으로 입력을 줄이는 방안도 비교한다 [설계 후보].
