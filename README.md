# SentrySearch × A2UI 영상 검색·분석 프로토타입

자연어로 영상 속 장면이나 비행 기록을 찾고, 검색 목적과 결과에 맞춰 검토 화면을 구성하는 웹 애플리케이션입니다. 예를 들어 여러 장면을 찾으면 썸네일을 모아 보여주고, 점수 비교까지 요청하면 같은 후보에 연결된 차트를 추가합니다.

실영상에서 **“전체 영상에서 평소와 다른 장면을 찾아줘”**를 입력하면 [SentrySearch Highlights](docs/adr/ADR-019-highlights.md)가 다른 구간들과 차이가 큰 후보를 보여줍니다. 드문 장면이 실제 이상 현상인지 재생해서 확인하세요. AirLock+ 비행 기록은 원본 CSV에서 필요한 열을 추출해 JSON으로 저장합니다. 기존 JSON에 원본 형식이 없으면 목록에는 JSON만 표시됩니다. 원본 형식을 표시하려면 아래의 prepare_airlock.py로 검색용 파일을 다시 생성하세요.

검색창에서 **픽셀 깨진구간 찾아줘**를 선택하면 전체 영상에서 검색합니다. 드론 레이싱 정상본과 손상 재현본은 별개 영상이며 각 결과에서 해당 원본만 재생합니다. [좌우 비교 실험](docs/benchmark-reports/2026-12-17-flight-quality.md)은 발표용으로 남겨 두었습니다. 비상업 연구용 영상과 로컬 인덱스는 저장소에 포함하지 않습니다.

**2026-12-17 기준** · 영상 검색과 비행 기록 조회를 macOS에서 시연했습니다. **Linux에서 처음 실행하는 팀원은 [Mock 시작하기](#quickstart)부터 진행하세요.** Linux GPU에서 실제 영상을 검색하려면 CUDA 연동 개발이 남아 있습니다. 기존 Qwen 서버가 Ollama라면 [언어 모델만 먼저 테스트](#ollama)할 수 있습니다.

| 하고 싶은 일 | 시작할 곳 |
|---|---|
| 화면 조작과 처리 흐름 확인 | [Mock 시작하기](#quickstart) · 모델 다운로드 불필요 |
| 실제 영상에서 장면 검색 | [Apple Silicon 실행](#mac) · Ollama와 MLX |
| 다른 Linux 컴퓨터의 Qwen 재사용 | [모델 구분과 Linux 이전](#linux) |
| 여러 팀원이 한 서버에서 접속 | [팀 접속 방법](#team) |
| 저장소 이전 및 개발 인수인계 | [이전 체크리스트와 남은 작업](#handover) |

## 구현 범위와 사용법

1. 첫 화면에서 영상 제목, 대표 이미지, 인덱싱 구간 수와 비행 기록 연결 여부를 확인합니다.
2. 검색창에 질문을 입력하거나 예시를 누릅니다. **요청 분석 → 영상 검색 → 화면 구성 → 완료** 순서로 진행됩니다. 각 단계에서 소요 시간, 모델 또는 처리 방식과 완료된 단계의 JSON을 확인할 수 있습니다.
3. 결과 카드나 목록을 선택해 해당 구간을 재생합니다. 점수 막대를 누르면 같은 후보가 선택됩니다. 그리드에서는 카드를 눌러 확대합니다.
4. 같은 대화에서 직전 결과를 대상으로 “두 번째 영상 보여줘”처럼 순번을 지정할 수 있습니다. 순번은 화면의 결과 순서입니다. 같은 영상의 다른 구간일 수 있습니다.

**검색 보고서**　각 결과의 ‘구간 보고서’를 누르면 해당 구간의 영상과 측정값을 확인할 수 있습니다. 전체 요약은 검색창에 ‘검색 결과를 보고서로 정리해줘’라고 입력하세요. 다음 검색 범위는 오른쪽 위 ‘검색 대상’에서 변경합니다. 현재 결과만 사용하며 검색이나 모델 추론을 다시 실행하지 않습니다. 구간을 눌러 재생하거나 텍스트로 저장할 수 있습니다. 기준 영상과 비교한 격자 비율은 화면 차이를 나타내며 통신 장애나 기체 고장을 진단할 수 없습니다.

**후속 질문을 직접 테스트하려면** 비행 기록이 연결된 AirLock 데이터로 아래 문장을 한 번에 하나씩 입력하세요. 결과가 나온 뒤 다음 질문을 입력합니다.

1. 주차장에 자동차가 여러 대 있는 장면을 모두 찾아줘
2. 이 중에서 고도가 가장 높은 것만 보여줘
3. 앞뒤 30초도 같이 보여줘

첫 검색의 후보 수는 topK로 제한됩니다. 둘째 질문은 그 후보 안에서만 비교하고 셋째 질문은 선택된 구간 양쪽을 영상 길이 안에서 늘립니다. [실측 결과와 오탐 사례](docs/benchmark-reports/2026-12-16-followups.md)를 참고하세요.

| 실제 검색 예시 | 기대 결과와 조건 |
|---|---|
| 바다와 모래사장이 가장 잘 보이는 장면을 찾아줘 | 유사도순 목록과 선택 구간 재생기 |
| 주차장에 자동차가 여러 대 있는 장면을 모두 찾아줘 | 후보가 여러 건이면 확대 가능한 그리드. 주차장 영상이 필요합니다. |
| 주차장 장면을 모두 찾아서 유사도도 비교해 줘 | 모든 후보에 숫자 점수가 있고 2건 이상이면 그리드와 점수 차트를 함께 구성 |
| 주차장이 보이는 장면 중 고도가 가장 빠르게 오른 구간을 보여줘 | 영상 유사도가 전체 평균 + 표준편차 이상인 후보 안에서 약 10초 순상승량 비교. 비행 기록이 없으면 확인 불가로 표시. 2,000구간 이하의 실제 인덱스 대상 실험입니다. |
| 고도가 가장 빠르게 오른 구간을 보여줘 | 동기화된 기록에서 약 10초간 순상승량이 가장 큰 구간과 고도 추이 |
| 고도 400m 이상인 장면을 모두 찾아줘 | 해당 고도 조건을 충족한 구간. 선택한 영상에 연결된 기록으로 수치와 그래프 표시 |
| 차량 기록이 끊긴 구간을 찾아줘 | 차량 데이터가 없는 시간 구간. 장비 고장 여부는 별도 확인이 필요합니다. |

**결과 해석** · “모두”라고 요청해도 반환 수는 `topK` 제한을 받습니다. 유사도 점수는 검출 확률이나 영상 품질을 뜻하지 않습니다. 기본 영상 인덱스는 30초 단위로 5초씩 겹칩니다. 예를 들어 0~30초, 25~55초가 연속 후보가 될 수 있습니다. 영상 끝에서는 더 짧아질 수 있습니다. 비행 기록 조회는 실제 시각을 기준으로 구간을 계산합니다.

## 시스템 구성

```text
브라우저 (React + A2UI Web Core)
    │ REST 요청 / SSE 진행 상황과 결과
    ▼
Core Harness (.NET 10) ─── SQLite 세션·실행 이력, 영상 참조·재생, 화면 검증
    ├── a2ui-service (FastAPI) ── 언어 모델로 요청 분석 및 검토 목적 판단
    │                            A2UI Agent SDK로 부품 조립·검증
    ├── sentrysearch-service (FastAPI) ── 질문 임베딩 → ChromaDB 영상 구간 검색
    └── FlightIndex (Harness 내부) ── 시간·고도·기록 유무 계산
```

영상은 실행 전에 수집하고 구간별 벡터를 저장합니다. 검색할 때 Harness가 질문을 분석한 뒤 영상 검색, 기록 조회 또는 [두 조건을 결합한 검색](docs/adr/ADR-015-combined-search.md)을 선택합니다. 화면 부품은 같은 후보 배열과 선택값(`/results`, `/selection`)을 공유합니다. Harness가 원래 검색 결과와 화면 연결을 검사하고, 생성에 실패하면 검증된 기본 화면을 시도합니다. 요청 분석 자체가 실패하면 검색은 중단됩니다.

| `VideoWorkflow__ComposeStrategy` | 모델과 서버의 역할 |
|---|---|
| `adaptive` | 모델이 검토 목적을 제안하고 서버가 표현, 후보 수, 점수 유무에 따라 부품과 연결을 결정합니다. 현재 연구의 중심입니다. |
| `dynamic` | 모델이 목록·재생기·차트 배치를 선택합니다. 명시적인 배치 요청 실험에 사용합니다. |
| `baseline` | 모델이 화면 전체의 Express 명세를 생성합니다. Mock은 모의 응답을 사용합니다. |
| `fallback_only` | 화면 구성 단계에서 모델 호출을 생략하고 기본 화면을 사용합니다. 요청 분석은 별도입니다. |

<a id="quickstart"></a>
## Mock 시작하기 · Linux와 macOS

저장소 루트에서 Bash로 실행합니다. 기본 공개 영상 7개와 정해진 검색 응답으로 화면·재생·오류 처리를 확인합니다. 질문을 바꿔도 의미 검색 정확도는 평가할 수 없습니다. Linux 대상 장비에서의 실행 검증은 아직 남아 있습니다.

**준비 도구** · Git, Bash, curl, lsof, [.NET SDK 10.0.405](harness/global.json), Node.js 22, pnpm 12.x, uv 0.13.x. Python 3.12는 uv가 관리합니다. 영상 처리는 PyAV와 imageio-ffmpeg 패키지를 사용합니다. 별도 시스템 ffmpeg 설치는 필요 없습니다.

첫 설치에는 패키지 저장소와 공개 영상 다운로드 경로에 접근할 수 있어야 합니다. Linux에서 `setup.sh`는 Playwright Chromium과 시스템 의존성을 설치하므로 관리자 권한이 필요할 수 있습니다. 폐쇄망에서는 의존성과 공개 자료의 반입 방법을 먼저 확인하세요.

```bash
# 저장소 루트에서 최초 1회
scripts/setup.sh
scripts/fetch-public-videos.sh
scripts/build-video-library.sh --library-root "$HOME/.sentrysearchpoc/library"
scripts/ingest-media.sh mock

# 이후 실행할 때
scripts/run-profile.sh mock
```

터미널에 표시되는 주소를 엽니다. 기본 주소는 [http://127.0.0.1:15173](http://127.0.0.1:15173)입니다. 실행 터미널에서 Ctrl+C를 누르면 이 스크립트가 시작한 프로세스를 종료합니다. 별도 시연에 사용한 15181은 저장소 기본 포트와 다릅니다.

다른 터미널에서 실행 상태를 확인합니다.

```bash
curl -fsS http://127.0.0.1:18080/health/ready
curl -fsS http://127.0.0.1:18080/api/info
curl -fsS http://127.0.0.1:18080/api/library
```

- 준비 상태, 프로파일·모델·화면 전략, 영상 목록을 순서대로 확인합니다. 웹 화면 상단에 `MOCK`이 표시됩니다.
- 빈 결과는 [Mock 빈 결과 예시](http://127.0.0.1:15173/?search=empty)를 열고 검색해 확인합니다.
- 기본 포트는 웹 15173, Harness 18080, SentrySearch 18081, A2UI 18082입니다. 로그는 `~/.sentrysearchpoc/run/<프로파일>/logs/`에 있습니다.

<a id="team"></a>
## 팀 접속 방법

기본 실행은 서버의 `127.0.0.1`에만 바인딩됩니다. 서버 담당자가 한 번 실행해 두면 SSH 접근 권한이 있는 팀원은 각자 PC에서 아래 명령을 실행합니다. 계정과 호스트는 실제 접속 정보로 바꿉니다.

```bash
ssh -N -L 127.0.0.1:15173:127.0.0.1:15173 사용자명@리눅스호스트
```

터널이 열린 동안 팀원 PC에서 [검색 화면](http://127.0.0.1:15173)을 엽니다. PC의 15173이 이미 사용 중이면 첫 번째 포트만 15174로 바꾸고 브라우저도 15174로 접속합니다. 웹 서버가 API와 영상 요청을 중계하므로 모델 서버 포트를 공유할 필요가 없습니다.

현재는 연구용 개발 서버입니다. SSH로 접근 가능한 사용자와 테스트 데이터를 한정하세요. 공유 환경의 사용자별 권한, 데이터 격리, 동시 부하와 상시 운영은 검증 전입니다. 사내 공용 서비스로 공개하기 전에 인증과 접근 제어를 준비해야 합니다.

<a id="mac"></a>
## Apple Silicon에서 실제 영상 검색

위 설치와 공개 영상 라이브러리 준비를 마친 후 Ollama 실행 파일과 Metal 사용 환경이 필요합니다. 기존에 실행한 Mock은 종료합니다. `fetch-models.sh`와 기본 설정은 전용 Ollama를 기동하므로 11434 포트가 비어 있어야 합니다.

```bash
cp -n config/profiles/local-ai.env.example config/profiles/local-ai.env
scripts/fetch-models.sh local-ai
scripts/ingest-media.sh local-ai
scripts/index-media.sh local-ai
scripts/run-profile.sh local-ai
```

목록용 썸네일은 인덱싱할 때 원본의 25% 지점에서 JPEG로 저장합니다. 기존 영상의 썸네일만 복구하려면 `scripts/index-media.sh local-ai --previews-only`를 실행합니다. GPU 환경에서는 `local-ai`를 `gpu`로 바꾸세요. 임베딩은 그대로 유지됩니다. 별도 인덱싱이 없는 mock은 `scripts/ingest-media.sh mock`에서 생성합니다.

[모델 목록](config/models/local-ai.yaml)에 고정한 Qwen3 4B와 Qwen3-VL-Embedding 2B MLX 4bit를 준비합니다. 기존 프로파일을 유지했다면 `VideoWorkflow__ComposeStrategy=adaptive`인지 확인합니다. GPU 접근이 제한된 개발 환경에서 사용한 별도 CPU 실행 스크립트는 이 기본 경로에 포함되지 않습니다.

### 선택 사항 · AirLock+ 비행 기록 추가

기본 공개 영상 7개에는 주차장과 비행 기록 예시가 포함되지 않습니다. 초기 시연에서는 [AirLock+](https://huggingface.co/datasets/zhiyundeng/AirLock-WACV2026) 영상 3개와 동기화 CSV를 추가했습니다. 출처는 Zhiyun Deng, Austin Case, Luis Sentis이며 시연 자료는 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)에 따라 재생본 변환과 기록 발췌를 했습니다. 팀에서 자료를 다시 배포할 때 출처와 변경 내용을 함께 표시합니다.

1. 실행 중인 스택을 종료합니다. 추가 영상은 `VIDEO_ROOT/airlock/DJI_1005_1080p.mp4`와 같은 이름으로 준비합니다. 해당 CSV는 별도 폴더에 `DJI_1005.csv`와 같이 둡니다. 시연에 사용한 번호는 1005, 1006, 1007입니다.
2. 아래 예시는 기본 macOS 경로를 사용합니다. CSV 폴더를 실제 경로로 바꿉니다. 영상 길이와 CSV 시간축이 일치해야 합니다.

```bash
scripts/ingest-media.sh local-ai
services/sentrysearch-service/.venv/bin/python scripts/prepare_airlock.py \
  /data/telemetry/synchronized \
  "$HOME/.sentrysearchpoc/media-work/media-manifest.json" \
  "$HOME/.sentrysearchpoc/media-work/flights.json"
```

3. `config/profiles/local-ai.env`에 아래 줄을 추가합니다. 이후 인덱스를 갱신하고 서비스를 다시 기동합니다. 인덱스 조건이 달라지면 기존 데이터를 보존하고 별도 DB 경로에서 다시 생성하세요.

```bash
Media__FlightIndexFile="$MEDIA_WORK_DIR/flights.json"
```

```bash
scripts/index-media.sh local-ai
scripts/run-profile.sh local-ai
```

첫 화면에서 대상 영상의 **비행 기록 연결됨** 표시를 확인합니다. 준비 스크립트는 `video_time_s`, `drone_altitude_m`, `vehicle_data_status`를 읽어 경과 시간, 고도와 차량 기록 가용성을 추립니다. 영상 제목은 [공개 영상 제목 파일](datasets/public/titles.json)의 상대 경로와 일치해야 합니다.

### 영상만으로 상승·하강 후보 찾기

추가 실험은 DJI 1001~1004 네 편을 더해 AirLock+ 7편을 사용합니다. 고속도로와 철도, 저고도 주택가, 도심 고층 건물, 수변과 공원 장면이 추가됩니다. 1001에는 차량 위치 기록이 없지만 드론 고도 기록은 있습니다. 기존 3편과 마찬가지로 원본, 동기화 CSV, 재생본과 인덱스를 준비합니다.

영상 추정은 선택 사항입니다. PyAV, OpenCV, NumPy가 준비된 분석 환경에서 저장소 루트를 기준으로 실행합니다. 아래 예시의 VIDEO_ROOT에는 airlock 폴더를 포함하는 원본 루트의 절대 경로를 지정합니다. 새 출력은 저장소 밖의 로컬 데이터 폴더에 둡니다.

```bash
PYTHON=services/sentrysearch-service/.venv/bin/python
OUT="$HOME/.sentrysearchpoc/motion.json"
"$PYTHON" scripts/prepare_motion.py "${VIDEO_ROOT:?영상 루트 설정 필요}" "$OUT" airlock/DJI_100{1,2,3,4,5,6,7}_1080p.mp4
Media__MotionIndexFile="$OUT" scripts/run-profile.sh local-ai
```

“영상만 보고 고도가 상승하는 것 같은 장면을 찾아줘” 또는 “영상만 보고 하강하는 것 같은 구간을 보여줘”를 입력하세요. 영상 자체의 10초간 화면 축척 변화로 판단하며 줌 변화에도 반응합니다. 기록이 함께 있는 영상은 “고도가 가장 빠르게 오른 구간을 보여줘”로 실측 검색을 별도로 해볼 수 있습니다.

평가할 때는 결과를 저장한 뒤 같은 영상의 비행 기록 JSON과 대조합니다. 아래 기준은 10초에 3m 이상 오른 구간, 3m 이상 내려간 구간, 그 외로 구분합니다.

```bash
"$PYTHON" scripts/evaluate_motion.py "$OUT" "${Media__FlightIndexFile:?비행 기록 JSON 경로 설정 필요}" --meters 3
"$PYTHON" scripts/test_motion.py
```

실험에서 10초에 3m 이상 내려간 하강 후보는 45건 중 1건뿐이었습니다. 화면의 확대만으로 실제 하강을 판단하면 오탐이 많습니다. 첫 후보의 시작·중간·끝 프레임을 함께 검토하세요.

[영상 추정 실측 비교](docs/benchmark-reports/2026-12-17-motion.md) · [동작 검색 실험](docs/benchmark-reports/2026-12-17-video-query.md) · [Instruct 후보 재판정 실험](docs/benchmark-reports/2026-12-17-instruct.md) · [영상 추정 설계와 제약](docs/adr/ADR-018-motion-estimates.md)

### 선택 사항 · 복합 검색에서 짧은 구간 재검증

기존 장면 후보와 최대 12초 단위 검색 결과가 겹치는 시간에 한해 비행 기록을 비교합니다. “주차장을 지나는 동안 제일 급하게 상승한 부분 찾아줘”로 시험하고 결과 상단의 **세부 검색 통과** 건수를 확인하세요. 실제 장면도 누락될 수 있어 기본 실행과 분리했습니다. [비교 결과](docs/benchmark-reports/2026-12-17-detail.md) · [설계](docs/adr/ADR-017-detail-search.md)

기본 인덱스 및 비행 기록을 먼저 준비합니다. 실제로 사용하는 임베딩 YAML을 별도 파일로 복사해 `$HOME/.sentrysearchpoc/detail.yaml`로 저장합니다. `dbPath`는 기존 인덱스와 겹치지 않는 새 절대 경로로 지정하고 `chunking.chunkDurationSec`은 12, `chunking.overlapSec`은 2로 설정합니다. 동일한 원본과 모델을 사용하세요. 기본 manifest 전체를 쓰면 실험 당시 드론 3편만 사용한 경우와 점수 분포가 다릅니다.

저장소 루트에서 첫 번째 터미널로 별도 검색 서비스를 실행합니다.

```bash
export AI_EGRESS_POLICY=local-only
export EMBEDDING_CONFIG="$HOME/.sentrysearchpoc/detail.yaml"
PYTHON=services/sentrysearch-service/.venv/bin/python
"$PYTHON" -m sentrysearch_service.index_media &&
"$PYTHON" -m uvicorn --factory sentrysearch_service.main:create_app --host 127.0.0.1 --port 18583 --workers 1
```

두 번째 터미널에서 준비 상태를 확인한 뒤 실행합니다.

```bash
curl -fsS http://127.0.0.1:18583/health/ready &&
Services__DetailSearchService=http://127.0.0.1:18583/ scripts/run-profile.sh local-ai
```

위 명령은 표준 MLX 환경용입니다. 이번 로컬 실험은 CPU 보조 경로로 검증했습니다. 서비스 주소를 생략하면 기존 1차 검색만 사용합니다. 지정한 서비스가 응답하지 않으면 복합 검색이 실패합니다.

<a id="linux"></a>
## Linux 이전과 기존 Qwen 모델 연결

먼저 Linux 장비 담당자에게 **모델의 역할, 서버 종류, 정확한 모델 ID, 접속 주소, 인증 방식, 사용 가능한 GPU와 메모리**를 확인합니다. 같은 Qwen 계열이어도 두 모델은 서로 다른 작업을 맡습니다.

| 역할 | 현재 시연 | 다른 모델로 바꿀 때 |
|---|---|---|
| 언어 모델 | Ollama의 `qwen3:4b`로 요청 분석과 화면 목적 판단 | JSON 형식의 구조화 응답과 한국어 질문을 확인합니다. 언어 모델만 바꾸면 영상 벡터를 다시 만들 필요가 없습니다. |
| 영상·텍스트 임베딩 | Qwen3-VL-Embedding 2B로 영상 구간과 질문을 같은 공간에 표현 | 8B 등으로 교체하면 해당 모델로 영상 전체를 다시 인덱싱합니다. 질문과 영상의 모델, 차원, 전처리 조건을 맞춥니다. |
| 비행 기록 계산 | Harness의 FlightIndex | 원본 영상과 동기화된 CSV 및 변환한 JSON이 필요합니다. 고도 계산에 LLM을 사용하지 않습니다. |

**현재 Linux 지원 경계** · [LLM 팩토리](services/a2ui-service/src/a2ui_service/adapters/llm/factory.py)는 Mock과 Ollama를 지원합니다. OpenAI 호환 vLLM 설정은 읽을 수 있지만 실행 어댑터가 없어 기동 시 거부합니다. [검색 어댑터](services/sentrysearch-service/src/sentrysearch_service/adapters/sentrysearch_adapter.py)는 실제 검색 백엔드로 `mlx`만 허용합니다. [Python 의존성](services/sentrysearch-service/pyproject.toml)도 현재 Apple Silicon용 SentrySearch 설치만 정의합니다. 따라서 **GPU 설정 파일을 복사하는 것만으로 Linux 전체 검색이 실행되지는 않습니다.**

<a id="ollama"></a>
### 기존 Ollama가 있을 때 · 요청 분석만 독립 테스트

아래 절차는 같은 Linux 장비에서 Ollama가 기본 포트로 실행 중이고 `scripts/setup.sh`를 완료한 경우입니다. 기존 서버를 재시작하거나 모델을 새로 받지 않습니다. 내려받은 저장소 루트에서 모델 목록을 확인하고 개인 설정 사본을 만듭니다.

```bash
curl -fsS http://127.0.0.1:11434/api/tags
cp -n config/llm/ollama-local.yaml config/llm/ollama-external.local.yaml
```

복사한 파일에서 `serverMode`를 `external`로 바꾸고 `model`에 목록의 정확한 이름과 태그를 입력합니다. 파일 끝의 **기존 managed 블록 전체**를 `managed: null` 한 줄로 교체합니다. 나머지 필수 설정은 유지합니다. `baseUrl`은 Ollama 루트 주소이며 `/v1`을 붙이지 않습니다. `think`, `contextLength`, `sampling.maxTokens`는 해당 모델의 지원 범위에 맞춥니다.

다음은 기존 스택과 겹치지 않도록 별도 포트에서 A2UI 서비스만 실행하는 예입니다.

```bash
AI_EGRESS_POLICY=local-only \
LLM_CONFIG="$PWD/config/llm/ollama-external.local.yaml" \
A2UI_CATALOGS="$PWD/catalogs/video/v1/catalog.json" \
services/a2ui-service/.venv/bin/python -m uvicorn a2ui_service.main:create_app \
  --factory --host 127.0.0.1 --port 19082 --workers 1
```

두 번째 터미널에서 아래 요청을 보냅니다. `/v1/info`의 모델명과 실제 응답의 `intent.workflow`, `intent.query`, `intent.topK`를 확인합니다. 모델 목록 조회만으로 추론 성공을 판단하지 않습니다. 테스트 종료 시 첫 터미널에서 Ctrl+C를 누릅니다.

```bash
curl -fsS http://127.0.0.1:19082/v1/info
curl -fsS http://127.0.0.1:19082/v1/intent \
  -H 'Content-Type: application/json' \
  -d '{"text":"해안선이 보이는 장면을 찾아줘","allowedWorkflows":["video.search.v1"],"locale":"ko-KR"}'
```

이 절차로 확인하는 범위는 언어 모델의 요청 해석까지입니다. vLLM만 실행 중인 장비에서는 아래의 OpenAI 호환 어댑터 개발이 먼저 필요합니다.

### Linux GPU 전체 연동 작업 순서

1. **환경 확인** · OS, GPU 드라이버, CUDA, 여유 VRAM, 기존 모델 서버의 사용 조건과 데이터 위치를 기록합니다. 사내 서버와 모델 환경은 별도로 유지합니다.
2. **언어 모델** · Ollama는 위 테스트를 진행합니다. vLLM이라면 [외부 서버 설정 예시](config/llm/vllm-external.example.yaml)를 바탕으로 OpenAI 호환 호출, 구조화 출력, 인증, 시간 제한과 오류 처리를 구현하고 테스트합니다. API 키는 환경변수로 전달합니다.
3. **임베딩** · Linux용 SentrySearch 의존성과 CUDA 실행 경로를 추가합니다. [CUDA 설정 예시](config/embedding/sentrysearch-cuda.example.yaml)의 `backend: local`, 모델 디렉터리, 차원, 장치, 인덱스 저장 경로를 검증합니다. 첫 실행에서 실제 장치와 벡터 길이를 확인합니다.
4. **프로파일** · [gpu.env.example](config/profiles/gpu.env.example)을 `config/profiles/gpu.env`로 복사합니다. `VIDEO_ROOT`, `MEDIA_WORK_DIR`, `LLM_CONFIG`, `EMBEDDING_CONFIG`를 절대 경로로 채웁니다. 임베딩 설정의 `media` 경로와 일치시킵니다. 추천 화면을 보려면 예제의 `baseline`을 `adaptive`로 변경합니다. 내부 모델 서버가 다른 장비라면 승인된 호스트만 `AI_ALLOWED_HOSTS`에 지정합니다.
5. **통합 검증** · 위 개발이 끝난 뒤 `scripts/ingest-media.sh gpu` → `scripts/index-media.sh gpu` → `scripts/run-profile.sh gpu` 순서로 검증합니다. 동일한 질문으로 검색된 구간, 재생, 모델명, 단계별 시간, 기본 화면 대체 여부를 기록합니다. 프로파일이 실제 서비스로 기동했는지 `/api/info`를 확인합니다.

<a id="handover"></a>
## 이전 체크리스트와 남은 작업

### GitHub 비공개 저장소로 옮기기 전

- [ ] `git status --short`와 `git ls-files --others --exclude-standard`로 미커밋 변경과 새 파일을 확인합니다. 특히 `adaptive.py`, `video_components.py`, `FlightIndex.cs`, `VideoTaskContract.cs`, 프론트엔드 부품, `scripts/prepare_airlock.py`, `datasets/public/titles.json`, 관련 테스트와 ADR을 함께 검토합니다. 새 파일을 빼면 클론한 환경에서 실행이 깨질 수 있습니다.
- [ ] `git diff --cached --stat`과 `git diff --cached`로 올릴 내용을 확인합니다. 모델 가중치, 영상, CSV, 인덱스, DB와 실행 로그, 인증 정보, 사내 주소와 경로는 제외합니다. CSV·JSON과 이미 추적 중인 파일은 `.gitignore`만으로 보호되지 않습니다.
- [ ] 저장소에는 설정 예제와 잠금 파일을 포함합니다. `config/profiles/local-ai.env`, `gpu.env`, `*.local.yaml`은 대상 장비에서 별도로 만듭니다. 기존 컴퓨터의 가상환경과 절대 경로를 복사하지 않습니다.
- [ ] 데이터는 승인된 별도 경로로 반입하고 대상 장비에서 수집 명세와 인덱스를 다시 생성합니다. 시연용 CPU 실행 파일과 별도 HTML 연동 맵은 이 저장소에 포함되지 않습니다.
- [ ] 새 디렉터리에 다시 클론한 다음 아래 검증을 수행합니다. 테스트 결과에는 OS, 모델 ID와 실행 프로파일을 함께 기록합니다.

### 검증 명령

```bash
scripts/verify.sh
scripts/e2e.sh mock
# Apple Silicon에서 모델 준비 후에만 실행
scripts/e2e.sh local-ai
```

`verify.sh`는 빌드, 정적 검사, 테스트와 계약 일치 여부를 확인합니다. E2E는 기존 실행 서버를 먼저 종료한 상태에서 수행합니다. 테스트용 DB를 초기화하고 공개 영상 준비와 서비스 기동까지 수행합니다. `scripts/export-contracts.sh`는 API 변경 시 계약 파일을 갱신하는 명령입니다.

### 개발 현황

| 구분 | 범위 |
|---|---|
| 구현 및 시연 | 자연어 검색, 영상 목록과 미리보기, 결과 구간 재생, 단계별 모델·시간·JSON, 그리드·목록·점수 차트, 결과 연결 검증, 비행 기록 조회와 그래프 동기화 |
| 부분 검증 | 별도 macOS 환경에서 공개 영상 10편, 102구간, 비행 기록 56,697건을 사용했습니다. 기존 MLX 63구간과 별도 CPU 실험 39구간을 함께 사용했습니다. 기본 설치로 동일한 결과가 재현된다는 보장은 없습니다. |
| 이전 우선 과제 | Linux 새 클론에서 Mock 검증, 기존 Qwen API 확인, CUDA 임베딩 지원, 필요 시 vLLM 연동, 실제 GPU 인덱싱 및 팀 동시 사용 검증 |
| 기능 고도화 | 여러 단계 전 후보 복원과 재생 위치 유지, 부품 자동 연결 확대, 잘못 구성된 부분만 수정, 영상·수치 복합 조건의 정확도 평가, 더 정밀한 장면 구간 탐색 |
| 평가 | 예시 밖 질문에 대한 검색 정확도와 화면 적합성, 모델별 응답 시간, 기본 화면 전환율 비교. 12개 유스케이스는 설계·평가 범위를 포함합니다. |

### 자주 막히는 지점

| 증상 | 확인할 곳 |
|---|---|
| “요청을 해석하지 못했습니다” | Harness 로그의 `INTENT_FAILED`와 A2UI의 `/v1/intent` 응답을 확인합니다. Ollama HTTP 500이면 모델 로딩, 장치 접근, 메모리와 서버 로그를 먼저 확인합니다. |
| 화면은 뜨지만 검색 결과가 매번 같음 | `MOCK` 여부를 확인합니다. 실제 검색은 인덱싱된 영상과 실제 검색 공급자가 필요합니다. |
| 서비스 시작 실패 | 기본 포트 사용 여부, 수집 명세와 원본 경로, 등록한 모델 ID, 서비스별 준비 상태 및 로그를 확인합니다. |
| 고도 질문에 그래프가 없음 | 비행 기록 연결 표시, `Media__FlightIndexFile`, 영상과 CSV의 시간축을 확인합니다. 고도 변화 폭이 1m 미만이면 수치만 표시합니다. |
| 점수 차트가 없음 | 후보 수, 각 후보의 `score` 유무와 화면 전략을 확인합니다. 실측 근거를 유사도 점수로 바꾸지 않습니다. |

## 관련 문서

- [최초 요구사항](PROJECT_BRIEF.md) · [개발 규칙](CLAUDE.md) · [진행 계획](docs/PLAN.md)
- [아키텍처](docs/ARCHITECTURE.md) · [API 및 화면 계약](docs/CONTRACTS.md) · [배포 설계](docs/DEPLOYMENT.md) · [설계 결정](docs/adr/)
- [유스케이스](docs/USE_CASES.md) · [화면 시나리오](docs/SCREEN_SCENARIOS.md) · [연구 계획](docs/RESEARCH.md) · [성능 평가](docs/BENCHMARK.md) · [기술 분석 자료](docs/references/)

### 결과 데이터에 따른 화면 구성 확인

`adaptive`에서 기록이 연결된 드론 영상과 비행 기록이 없는 영상을 각각 선택하고 같은 질문으로 검색합니다. 예를 들어 “건물이 보이는 장면 찾아줘”로 두 구간 이상의 고도 기록이 나오면 구간별 기록 비교표가 붙습니다. 같은 항목을 비교할 수 없으면 표를 생략합니다. 자이로 기록이 있는 경우에는 기체 회전과 자이로 변동도 비교할 수 있습니다.

### 검색한 장면의 전후 맥락과 차이 확인

결과의 플레이어에서 전후 3초를 포함하거나 0.5배속으로 다시 볼 수 있습니다. 같은 카메라의 동기화된 기준 영상이 있는 경우에만 두 재생본의 차이를 별도로 계산할 수 있습니다. 동일한 프레임 수, 해상도, 고정 프레임률, 시작 시각이 필요합니다. 서로 다른 비행·시점이나 화각이 달라진 영상에는 사용하지 않습니다.

```bash
services/sentrysearch-service/.venv/bin/python scripts/prepare_visual_evidence.py \
  "$MEDIA_MANIFEST" "$VIDEO_ROOT" "$MEDIA_WORK_DIR" \
  quality/UZH-Race1-clean.mp4 quality/UZH-Race1-loss.mp4 "$MEDIA_WORK_DIR/evidence.json"
export Media__VisualEvidenceFile="$MEDIA_WORK_DIR/evidence.json"
```

OpenCV와 NumPy가 설치된 분석 환경에서 실행한 뒤 Harness를 시작합니다. 이 도구는 첫 재생 후보를 사용하며 기존 출력 파일을 덮어쓰지 않습니다. 재생본을 교체하면 새 파일로 다시 계산하고 설정을 갱신합니다. 기준 영상과 비교한 밝기 차이는 압축·노출 차이에도 민감합니다. 이 수치로 전송 손실률이나 고장 원인을 추론할 수 없습니다.
