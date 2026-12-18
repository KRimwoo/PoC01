# DEPLOYMENT — 실행환경, 모델 설정, 이전 절차

## 1. 환경 비교와 전환 전략
| 구분 | 현재: 개인 개발 (MacBook Air, arm64, 16GB) | 이후: 사내 시스템 (Linux GPU) |
|---|---|---|
| 코드 | 동일 | 동일 (git clone/pull) |
| 생성형 LLM | Mock, Ollama(managed), 공개 모델 | 기존 vLLM(external) 또는 프로젝트 기동 vLLM(managed) |
| 영상 임베딩 | Mock, SentrySearch `mlx`(공개 모델) | SentrySearch `local`(CUDA, 사내 모델 경로) |
| 영상 데이터 | **공개 라이선스 영상** | 사내 영상 |
| 외부 API 정책 | `public` 허용(명시할 때만) | `local-only` |

**전환 원칙:** 사내로 옮길 때 바꾸는 것은 설정 파일(`config/llm/*.yaml`, `config/embedding/*.yaml`, 프로파일 env), 인덱스, 영상 루트뿐이다. 코드는 바꾸지 않는다.

## 2. 프로파일과 설정 파일
```
config/
  profiles/{mock,local-ai,gpu}.env.example     # 활성 LLM/임베딩 설정 선택, 서비스 주소 (Git 등록: 템플릿만)
  llm/{mock,ollama-local,vllm-external,vllm-managed}.example.yaml
  embedding/{mock,sentrysearch-mlx,sentrysearch-cuda,sentrysearch-litellm-proxy}.example.yaml
.env.local, config/**/*.local.yaml                # 실제 값 (Git 제외)
```

### 2.1 프로파일 env 핵심 키
| 키 | 설명 |
|---|---|
| `PROFILE` | `mock` / `local-ai` / `gpu` |
| `LLM_PROFILE`, `EMBEDDING_PROFILE` | 사용할 설정 파일 이름 |
| `AI_EGRESS_POLICY` | `local-only` / `allowlist` / `public` |
| `AI_ALLOWED_HOSTS` | allowlist 모드의 허용 호스트 |
| `VIDEO_ROOT` | 원본 영상 루트(읽기 전용) |
| `MEDIA_WORK_DIR`, `MEDIA_MANIFEST`, `MEDIA_CONFIG` | 수집 결과 위치와 수집 설정 (ADR-009). Harness 설정 `Media__VideoRoot`, `Media__WorkRoot`, `Media__ManifestPath` |
| `HARNESS_URL`, `A2UI_SERVICE_URL`, `SENTRYSEARCH_SERVICE_URL` | 서비스 주소 |

### 2.2 LLM 설정 스키마 (a2ui-service 소유, 초안)
```yaml
provider: openai_compatible        # mock | openai_compatible | ollama
serverMode: external               # external(기존 서버 재사용) | managed(스크립트가 기동)
baseUrl: http://gpu-host:8000/v1
model: Qwen/Qwen3-32B              # 서버에 등록된 모델 ID (vLLM: --served-model-name)
apiKeyEnv: LLM_API_KEY             # 키 자체가 아니라 환경변수 이름
structuredOutput:
  mode: json_schema                # json_schema | vllm_structured_outputs | ollama_format | none
sampling:                          # 요청마다 전부 명시해서 전송 (vLLM generation_config 기본값 혼입 방지)
  temperature: 0.2
  topP: 0.95
  maxTokens: 4096
  seed: 42
timeouts: {connectMs: 3000, requestMs: 120000}
# provider=ollama일 때만 (ADR-010): think(사고 출력 여부)와 contextLength(num_ctx)를 반드시 명시한다.
#   think: false
#   contextLength: 12288           # Ollama 기본 4096은 긴 프롬프트를 오류 없이 잘라낸다
managed:                           # serverMode=managed일 때만
  engine: vllm                     # vllm | ollama
  modelPath: /models/qwen3-32b     # 로컬 모델 경로 또는 HF ID
  args: ["--generation-config", "vllm", "--max-model-len", "16384"]
  env: {VLLM_NO_USAGE_STATS: "1", HF_HUB_OFFLINE: "1"}
```

### 2.3 임베딩 설정 스키마 (sentrysearch-service 소유, 초안)
```yaml
provider: sentrysearch             # mock | sentrysearch
backend: local                     # local | mlx | litellm | gemini | qwen-cloud
model: /models/Qwen3-VL-Embedding-8B   # 로컬 모델 디렉터리 절대 경로만 (ADR-010, 자동 다운로드 없음)
dimensions: 768
quantize: auto                     # auto | true | false (true는 CUDA 전용)
expectedDevice: cuda               # cuda | mps | cpu | any — 선택이 아니라 검증 조건
cudaVisibleDevices: "0"
offline: true                      # HF_HUB_OFFLINE=1 강제
dbPath: /data/sentrysearch/index-qwen8b        # index-manifest.json이 함께 생긴다
media: {manifest: /data/media-work/media-manifest.json, sourceRoot: /data/videos, workRoot: /data/media-work}  # 수집 결과 (ADR-009)
chunking: {chunkDurationSec: 30, overlapSec: 5, preprocess: true, targetHeight: 480, targetFps: 5, skipStill: true}  # 바꾸면 재인덱싱
litellm: {apiBase: null, apiKeyEnv: null}   # backend=litellm일 때 (사내 게이트웨이)
queue: {limit: 8, timeoutMs: 30000}
```

## 3. 기동 시 검증 (요약)
상세 순서는 [ARCHITECTURE §10.4](ARCHITECTURE.md). 공통 규칙:
- 하나라도 실패하면 0이 아닌 exit code로 종료한다. Mock이나 다른 Provider로 대체하지 않는다.
- `/health/ready`는 모든 검증을 통과한 뒤에만 200을 반환한다.
- `/v1/info`는 실제 적용된 설정(비밀값 제외)과 모델 식별 정보를 반환한다.
- 외부 API 차단은 backend 이름이 아니라 **실제 접속 호스트**로 판정한다. 다음 세 가지는 묵시적 외부 호출 경로이므로 각각 차단한다.
  - SentrySearch `get_embedder()`의 기본값이 gemini다.
  - SentrySearch litellm backend가 외부 프로바이더로 갈 수 있다.
  - Ollama 로컬 API로 cloud 모델이 실행될 수 있다. 서버를 `OLLAMA_NO_CLOUD=1`로 기동하고 cloud 모델을 거부한다.

## 4. LLM 서버: 기존 서버 재사용 vs 직접 실행
| 항목 | external (기존 서버 재사용) | managed (프로젝트가 기동) |
|---|---|---|
| 대상 | 사내 Linux의 기존 vLLM | macOS: Ollama / Linux: 사내 서버가 없거나 실험용으로 별도 모델이 필요할 때 vLLM |
| 기동·종료 | 하지 않음 (기존 서비스 무변경) | `scripts/llm-server/start.sh <llm-profile>`가 설정의 `managed` 블록으로 실행 |
| 검증 | 모델 존재, 구조화 출력 smoke, 버전 기록 | 동일 + 기동 완료 대기 |
| 재현성 | 서버 기동 인자를 알 수 없으면 "미확인"으로 기록 | 기동 인자 전체를 기록 |
| 주의 | 기존 서버의 `generation_config` 적용 여부를 모르면 sampling 파라미터를 전부 명시해 영향을 차단 | GPU 공유 시 기존 서비스와 메모리 충돌 여부를 확인 |

macOS의 managed LLM 기본은 Ollama(공식 macOS 지원)다. vLLM의 Apple Silicon 지원은 커뮤니티 플러그인(vLLM-Metal)뿐이라 기준 환경으로 쓰지 않는다.

## 5. 모델 변경 시 절차
| 변경 내용 | 재기동 | 재인덱싱 | 후속 |
|---|---|---|---|
| LLM 모델·서버 주소·sampling·구조화 출력 방식 | a2ui-service (managed면 LLM 서버도) | 불필요 | Baseline 벤치마크 재측정 |
| 임베딩 backend 또는 모델(가중치) | sentrysearch-service | **필요** | 회귀 질의 세트 확인, 벤치마크 재측정 |
| dimensions, quantize, 청크·전처리 설정 | sentrysearch-service | **필요** (SentrySearch collection 이름에 반영되지 않으므로 새 `dbPath` 사용) | 동일 |
| 같은 모델의 device 변경(cuda↔cpu) | sentrysearch-service | 원칙상 불필요 | 수치 차이가 있을 수 있으므로 회귀 질의 세트로 확인 |
| 영상 추가 | 불필요 | 증분 인덱싱(SentrySearch 지원) | manifest의 파일 수 갱신 |

### 5.1 재인덱싱 절차
1. 새 임베딩 설정 파일을 만든다(새 `dbPath`).
2. `scripts/index.sh <embedding-profile>`를 실행한다. 이 스크립트는 같은 설정으로 `sentrysearch index` CLI를 호출하고, 끝나면 `index-manifest.json`을 생성한다.
3. 인덱싱 결과(`sentrysearch stats --json`)를 확인하고 DLQ(실패 청크)가 비어 있는지 본다.
4. `EMBEDDING_PROFILE`을 바꾸고 sentrysearch-service를 재기동한다. 기동 검증이 manifest·collection·차원 일치를 확인한다.
5. 회귀 질의 세트를 실행하고 결과를 기록한다.
6. 이전 인덱스는 롤백용으로 보관하고, 삭제는 수동으로 한다.

## 6. sentrysearch-service 생명주기
1. 기동: 설정 검증 → 정책 검사 → device 확인 → `get_embedder(backend, model=…)` 명시 초기화 → `SentryStore` 오픈 → manifest·collection 메타데이터 대조 → warmup 쿼리.
2. uvicorn worker는 1개로 고정한다. 추론은 단일 스레드 executor로 직렬화하고, 큐 상한을 넘으면 429를 반환한다.
3. 설정 변경은 재기동으로만 반영한다(런타임 hot reload 없음. SentrySearch embedder가 전역 싱글톤이기 때문).

Python 환경:
- macOS: `uv`로 Python 3.12 venv를 만들고 `sentrysearch[mlx]`를 commit 고정(git URL + rev)으로 설치한다.
- Linux: 사내 SentrySearch 래퍼는 없음이 확인되었으므로 Wrapper를 배포한다. 기존 SentrySearch 설치 환경은 변경하지 않는다. 다음 중 하나를 단계 4에서 결정한다.
  - (a) 기존 venv를 읽기 전용으로 재사용
  - (b) 같은 commit으로 별도 venv 구성
- ChromaDB 동시 접근(기존 CLI와 Wrapper가 같은 경로를 쓸 때)의 안전성은 [확인 필요]다.

## 7. 공개 테스트 영상과 수집 (현재 단계)
- 사용 조건: 권리가 명확한 공개 영상만 쓴다. 영상 파일과 파생본은 Git에 등록하지 않는다.
- 사용자 요구(2026-12-14): 실제 상공에서 찍은 영상(드론·헬기·위성·ISS), 여러 포맷 지원, 특정 브라우저·하드웨어·시스템 도구 비의존(ADR-009).

### 7.1 원재료 (`datasets/public/manifest.yaml`, `scripts/fetch-public-videos.sh`)
| id | 내용 | 출처·권리 | 길이(s) |
|---|---|---|---|
| `ksc-shoreline-drone` | KSC 해안 드론 | NASA Image and Video Library | 124.2 |
| `ksc-pad39b-water-flow-drone` | 39B 발사대 살수 시험 드론 | NASA | 148.47 |
| `ksc-lc49-wetland-drone` | LC-49 습지 드론 | NASA | 138.18 |
| `maf-hurricane-ida-damage-drone` | 허리케인 아이다 피해 공장(미추드) 드론 | NASA | 213.78 |
| `ssc-sls-core-stage-birdseye` | SLS 코어 스테이지 시험 조감 | NASA | 165.13 |
| `iss-hurricane-ian-flyover` | ISS에서 본 허리케인 이언 | NASA | 658.97 |
| `gsfc-goddard-aerial` | 고다드 시설 항공 촬영 | Wikimedia Commons, Public domain (NASA SVS) | 79.97 |

- NASA 미디어 이용 지침: https://www.nasa.gov/nasa-brand-center/images-and-media/ . 메타데이터(XMP UsageTerms)에 "Restricted Internal Use" 표기가 있는 후보는 제외했다.
- 다운로드는 `images-assets.nasa.gov`, `upload.wikimedia.org`만 허용하고 크기·sha256(있으면 sha1)을 검증한다. NASA는 해시를 공개하지 않으므로 sha256은 2026-12-14에 내려받은 파일로 기록했다. 저장 위치: `~/.sentrysearchpoc/downloads`.

### 7.2 다중 포맷 테스트 라이브러리 (`datasets/public/library.yaml`, `scripts/build-video-library.sh`)
- 원재료를 패키지 ffmpeg로 서로 다른 컨테이너·코덱으로 만들어 `VIDEO_ROOT`(mock 기본 `~/.sentrysearchpoc/library`)에 둔다. 결과는 PyAV로 검사해 `expect`와 다르면 실패한다.
- 구성: H.264/MP4, H.264/MOV, MPEG-4 Part 2/AVI(+MP2), AV1/MP4, HEVC/MKV, MPEG-2/TS(+MP2), VP8/WebM(원본).
- 사내 전환 시 이 단계는 없다. `VIDEO_ROOT`를 사내 영상 루트(읽기 전용)로 바꾼다.

### 7.3 수집 (`scripts/ingest-media.sh <profile>`, ADR-009)
- 입력 `VIDEO_ROOT`(읽기 전용), 출력 `MEDIA_WORK_DIR`(재생본·인덱스 사본, `VIDEO_ROOT` 밖이어야 함)와 `MEDIA_MANIFEST`. 설정 `MEDIA_CONFIG`(`config/media/default.yaml`).
- 종료 코드: 0 성공, 1 일부 파일 실패(manifest에서 제외하고 목록 출력), 2 설정 오류.
- Harness는 기동 시 manifest를 검증한다. 수집하지 않고 기동하면 Harness가 기동을 거부한다.
- `scripts/e2e.sh mock`은 내려받기 → 라이브러리 → 수집 → 스택 기동 순서로 실행하고, 이미 있는 결과는 재사용한다.

### 7.4 mock 검색 결과
- `datasets/public/mock-search-fixtures.yaml`: 라이브러리 7개 포맷에서 한 구간씩, 검색어와 무관한 고정 결과다. 구간은 샘플 프레임으로 장면을 확인해 정했고 정답 라벨이 아니다.
- [단계 3] 질의 세트와 정답 라벨(구간)은 `datasets/public/queries.yaml`에 직접 작성한다.

## 7.5 local-ai 프로파일 실행 (macOS, ADR-010)
1. `scripts/setup.sh` — sentrysearch-service에 `mlx` extra(SentrySearch commit 고정, mlx 0.32.2, mlx-vlm 0.7.2) 포함.
2. 모델 준비 (한 번):
   - 임베딩: `arthurcollet/Qwen3-VL-Embedding-2B-mlx-4bit` revision `99b57b385f543a94c46d9f8e85a354de4c836b37` → `~/.sentrysearchpoc/models/Qwen3-VL-Embedding-2B-mlx-4bit` (1.7 GB).
   - LLM: Ollama(`brew install ollama`, 0.40.22 확인) + `qwen3:4b` → `OLLAMA_MODELS=~/.sentrysearchpoc/models/ollama` (2.5 GB).
   - 사내 전환 시 두 경로를 사내 모델 위치로 바꾼다(설정만 변경).
3. `cp config/profiles/local-ai.env.example config/profiles/local-ai.env`
4. `scripts/ingest-media.sh local-ai` → `scripts/index-media.sh local-ai` (공개 라이브러리 기준 수십 분, `docs/references/sentrysearch-usage-2026-12-14.md` §4)
5. `scripts/run-profile.sh local-ai` 또는 `scripts/e2e.sh local-ai`

결과 화면 생성 방식은 프로파일의 `VideoWorkflow__ComposeStrategy`로 정한다(`adaptive` | `dynamic` | `baseline` | `fallback_only`, 필수). local-ai 예제는 `adaptive`로 검색 목적과 결과에 맞춰 화면을 정한다(ADR-012). `dynamic`에서는 모델은 배치만 고르고 서버가 화면을 조립한다(ADR-011). 기존 `config/profiles/local-ai.env`를 유지하는 경우 이 값을 직접 바꾼다. 전체 Express 생성 측정은 ADR-010 §5.1, dynamic 배치 정확도는 `docs/benchmark-reports/2026-12-16-uc01-dynamic-layout.md`에 있다. `baseline`을 쓰는 프로파일은 Harness `Services__A2uiTimeout`을 LLM `requestMs × MaxComposeAttempts`보다 길게 둔다.

미디어 관련 Harness 설정(ADR-011)
- `Media__FfmpegPath`(필수): 썸네일용 패키지 ffmpeg 절대 경로. `scripts/lib/stack.sh`가 미디어 엔진 환경에서 자동으로 채운다. 시스템 ffmpeg로 대체하지 않는다.
- `Media__TitlesFile`(선택): 영상 표시 제목 JSON `{sourceRef: 제목}`. 공개 라이브러리는 `datasets/public/titles.json`, 사내 환경은 자체 파일을 지정하거나 생략한다(생략 시 "영상 NN").

E2E 데이터 분리: `scripts/e2e.sh <profile>`은 `~/.sentrysearchpoc/e2e/<profile>`에만 DB·로그를 쓴다. 운용 DB(`~/.sentrysearchpoc/run/<profile>/harness.db`)는 건드리지 않는다. 다른 스택이 포트를 쓰고 있으면 시작하지 않는다.

## 8. macOS 개발 환경 준비 (단계 1, 승인 후 실행)
필요 도구: .NET 10 SDK, Node 22 LTS, pnpm, uv(Python 3.12 관리), Ollama(local-ai 프로파일, 선택). ffmpeg는 설치하지 않는다: sentrysearch-service의 Python 패키지(PyAV, imageio-ffmpeg)에 포함되어 있다(ADR-009).

## 9. Linux 이전 절차 (단계 4)
1. **읽기 전용 조사** `scripts/linux-discovery.sh` (변경 명령 없음):
   - OS, CPU 아키텍처, GPU(`nvidia-smi`), CUDA·드라이버
   - 리스닝 포트와 프로세스, systemd 유닛, `docker ps`(가능 시)
   - vLLM 버전, 서빙 모델, 포트, 기동 인자(`--generation-config`, structured output 백엔드)
   - SentrySearch 설치 위치·commit·Python 버전·extras, 인덱스 경로, `sentrysearch stats --json`
   - 사내 로컬 모델 저장 경로(LLM, 임베딩)
   - .NET, Node, uv 사용 가능 여부
2. 조사 결과를 `docs/references/linux-environment-<date>.md`로 기록한다(내부 경로·호스트 마스킹).
3. 사내용 설정 파일을 작성한다: `config/llm/vllm-external.local.yaml`, `config/embedding/sentrysearch-cuda.local.yaml`, `AI_EGRESS_POLICY=local-only`.
4. 기존 인덱스를 재사용할 수 있는지 판정한다. manifest가 없으면 collection 메타데이터와 인덱싱 당시 설정을 조사해 manifest를 작성하거나, 새로 인덱싱한다.
5. 기동 순서: sentrysearch-service ready → a2ui-service ready → Harness(정책 검증) → Renderer.
6. UC01 실제 질의로 영상 재생까지 확인하고, 계약 테스트를 real 서비스에 실행한다.

## 10. 플랫폼 차이 대응
- ARM64/x86-64: uv universal lock, pnpm lock. 네이티브 모듈을 확인한다.
- CUDA, torch, MLX 의존성은 sentrysearch-service에만 둔다. MLX는 darwin/arm64 마커로 한정한다(upstream extras가 이미 마커를 씀).
- 경로: 서비스 계약은 POSIX 상대 경로(`sourceRef`)를 쓴다.

## 11. Docker Compose
Linux의 기존 서비스 배치와 GPU 할당 방식을 확인한 뒤 결정한다. 그 전까지는 스크립트 기반 실행이 기본이다.

## 12. Git 등록 금지
실제·공개 영상 파일, 내부 로그, `.env.local`, `*.local.yaml`, 모델 가중치, ChromaDB 인덱스, SQLite DB, 벤치마크 원시 결과, Linux 조사 원본.

### AirLock+ 비행 기록 연결 (선택)

[AirLock+](https://huggingface.co/datasets/zhiyundeng/AirLock-WACV2026) · Zhiyun Deng, Austin Case, Luis Sentis · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · 재생본 변환 및 측정값 발췌.

1. 별도 라이브러리의 `airlock/` 아래에 공개 1080p 파일 DJI_1005, 1006, 1007을 원래 파일명으로 둔다. 미디어 설정의 경로를 맞추고 수집과 인덱싱을 실행한다. 동기화 CSV는 영상 폴더 밖에 둔다.
2. `python3 scripts/prepare_airlock.py <동기화-CSV-폴더> <media-manifest.json> <flights.json>`으로 비행 기록을 준비한다.
3. 프로파일에 `Media__FlightIndexFile`을 flights.json 절대 경로로 설정하고 Harness를 시작한다. 설정이 없으면 영상 검색만 제공한다. 브라우저에서 별도 첨부가 필요 없다.

실험용 CPU 샘플 인덱스는 정식 MLX 인덱스와 경로를 분리한다. 정식 MLX 실행 시 혼합 인덱스를 재사용하지 않는다.

## 13. 배포 묶음 (ADR-021)

Linux GPU 장비(또는 macOS)에서 개발 도구 없이 실행하는 형태다.

- 만들기(개발 장비): `scripts/package.sh linux-x86_64` → `dist/sentrysearch-poc-linux-x86_64-<version>.tar.gz`. macOS 검증용은 `darwin-arm64`.
- 실행(대상 장비): 압축을 풀고 `./poc start`를 실행한다.
  - 설정이 없으면 설정 화면이 열린다(터미널에 일회용 토큰이 붙은 주소가 나온다).
  - 입력하는 값은 영상 폴더, 데이터 폴더, 임베딩 모델 폴더, LLM(서버 주소+모델 또는 모델 폴더+`vllm` 실행 파일)이다.
- 묶음의 `README.md`에 요구 사항·명령·데이터 폴더 구조·문제 해결을 정리했다.
- 사용자 설정은 `poc.toml` 하나다(모든 키 필수). 실행기가 이 값으로 `config/embedding`·`config/llm`과 같은 스키마의 설정을 `<데이터 폴더>/generated/`에 만든다.
- 개발 스크립트(`scripts/run-profile.sh`)와 프로파일 env는 그대로 개발용으로 쓴다.
- 저장소에서 바로 실행: `git clone … && ./poc start`. 루트 `poc`가 빌드 도구(.NET SDK, Node.js, pnpm, uv)를 필요할 때 `.tools/`에만 받고 `scripts/package.sh <대상> --out .tools/app`으로 빌드한 뒤 같은 실행기를 띄운다. 설정(`poc.toml`)과 도구는 저장소 루트에 둔다(`POC_HOME`). 커밋이나 작업 트리가 바뀌면 다시 빌드한다.
