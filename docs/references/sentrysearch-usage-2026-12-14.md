# SentrySearch 사용 기록 (2026-12-14, 단계 3)

소스 분석(`source-analysis-2026-12-14.md`)에 더해, 이 프로젝트에서 **직접 설치·실행하면서 확인한 사실**을 적는다.
표기: [확인] 직접 실행·소스로 확인 / [측정] 이 Mac에서 잰 값(1회, 조건 명시) / [추정] 확인 전 판단 / [확인 필요].

- 대상: `ssrajadh/sentrysearch` commit `526c9d0874a447ed080a099be72a4b94911959ae` (v0.1.0)
- 환경: macOS 15.4.1, Apple Silicon arm64, RAM 16 GB, Python 3.12 (sentrysearch-service venv)

## 1. 한 줄 요약
SentrySearch는 "영상을 30초 단위 청크로 잘라 멀티모달 임베딩 모델(Qwen3-VL-Embedding 등)로 벡터화하고, 자연어 질의를 같은 공간에 임베딩해 ChromaDB에서 코사인 유사도로 찾는" 도구다. 결과는 `(파일, 시작초, 끝초, 유사도)` 목록이며, 장면 설명문이나 객체 검출 결과는 만들지 않는다.

## 2. 구성과 동작 흐름 [확인]
1. **청크 분할** (`chunker.chunk_video`): ffmpeg로 `chunk_duration`(기본 30 s), `overlap`(기본 5 s) 간격으로 임시 mp4를 만든다. 마지막 청크의 `end_time`은 영상 길이를 넘을 수 있다.
2. **정지 화면 건너뛰기** (`is_still_frame_chunk`): 프레임 변화가 거의 없는 청크는 임베딩하지 않는다(기본 켜짐).
3. **전처리** (`preprocess_chunk`): 높이 480 px, 5 fps로 줄인 사본을 만든다(기본 켜짐).
4. **임베딩** (`embedder`): backend별 구현. MLX backend는 청크에서 **1 fps, 최대 32프레임**을 뽑아 모델에 넣는다(`MLXEmbedder` 기본값, `get_embedder`로는 바꿀 수 없음). 출력 768차원.
5. **저장** (`store.SentryStore`): ChromaDB PersistentClient, 컬렉션은 backend+model별로 분리(`hnsw:space=cosine`). 메타데이터는 `source_file`(절대 경로), `start_time`, `end_time`. 청크 id는 `source_file`+`start_time`에서 만든다 → 같은 파일·같은 시작이면 재사용.
6. **검색** (`search.search_footage`): 질의 텍스트를 임베딩 → ChromaDB top-N → `similarity_score = 1 - cosine distance`. `dedupe_threshold`로 서로 비슷한 결과를 줄일 수 있다.

## 3. 직접 써 보며 확인한 주의점
| 항목 | 내용 | 이 프로젝트의 대응 |
|---|---|---|
| 지원 포맷 [확인] | `SUPPORTED_VIDEO_EXTENSIONS = (".mp4", ".mov")`만 인덱싱 | 수집(ingest)이 그 밖의 포맷을 MP4 인덱스 사본으로 만든다 (ADR-009) |
| ffmpeg 선택 [확인] | PATH의 ffmpeg가 실행되면 그것을 쓴다. 이 Mac에서는 Homebrew `/opt/homebrew/bin/ffmpeg`가 잡혔다 | 서비스·인덱서가 기동 시 패키지 ffmpeg(imageio-ffmpeg) 링크를 PATH 맨 앞에 두고 `shutil.which`로 확인 |
| CLI의 DB 경로 [확인] | `index`/`search` CLI에 DB 경로 옵션이 없다. 항상 `~/.sentrysearch/db`, DLQ는 `~/.sentrysearch/dlq.json` | CLI를 쓰지 않고 모듈 함수로 인덱싱. DB 경로는 설정(`dbPath`)으로만 |
| `.env` 자동 로딩 [확인] | CLI(`cli.py`)가 `~/.sentrysearch/.env`를 읽는다(API 키 등) | CLI 모듈을 import하지 않는다 |
| 기본 backend [확인] | `get_embedder()` 기본값이 `gemini`(외부 API) | 기동 시 backend·모델을 명시 초기화, 외부 backend는 egress 정책으로 거부 |
| mlx-vlm 호환성 [확인] | extra 범위(`mlx-vlm>=0.7.1,<0.9`) 안의 **0.8.4에서 모델 로딩 실패** (`load_encoder_model() got multiple values for keyword argument 'config_overrides'`) | upstream lock과 같은 `mlx==0.32.2`, `mlx-vlm==0.7.2`로 고정 → 로딩 성공 |
| PyAV 버전 [확인] | `local`(torch) extra는 `av<19`를 요구. `mlx` extra는 요구하지 않음 | MLX 환경에서는 `av==19.1.0`과 공존 가능 |
| FFmpeg 라이브러리 중복 [확인] | mlx-vlm이 끌어오는 OpenCV(`cv2`)와 PyAV가 각자 libavdevice를 포함해, 같은 프로세스에서 둘 다 로드되면 macOS objc가 클래스 중복 경고를 낸다 | 검색·인덱싱 프로세스에서 PyAV를 import하지 않도록 정리 (`adapters/packaged_ffmpeg.py` 분리, import 규칙 테스트로 강제) |
| 텔레메트리 [확인] | chromadb 1.5.9의 posthog `capture`는 빈 함수이고 posthog 패키지도 없다 | 그래도 `ANONYMIZED_TELEMETRY=False`, `HF_HUB_OFFLINE=1`을 설정 |
| 모델 지정 [확인] | MLX는 별칭(`qwen2b` → `arthurcollet/Qwen3-VL-Embedding-2B-mlx-4bit`), HF repo id, 로컬 경로를 받는다. 로컬에 없으면 HF Hub에서 내려받는다 | 로컬 디렉터리 절대 경로만 허용(오프라인). 모델 revision을 설정 주석과 지문으로 기록 |
| 프로세스 전역 상태 [확인] | `get_embedder()`는 전역 싱글톤. backend를 바꾸려면 `reset_embedder()` 후 재생성 | 서비스 프로세스 1개 = backend 1개, worker 1개 |
| 반환 경로 [확인] | 결과의 `source_file`은 인덱싱한 파일의 절대 경로 | 인덱스 사본 경로 → 수집 manifest로 원본 `sourceRef` 복원. 없는 경로는 오류(대체 금지) |
| 중단 후 재개 [확인] | 청크 id가 `source_file`+시작 시각에서 결정되고 `add_chunk`가 청크 단위로 저장된다. 인덱싱 중 프로세스를 끊어도 끝난 청크는 남는다 | 인덱서가 기존 청크 id를 확인해 건너뛴다. 63개 중 20개에서 끊긴 뒤 재실행하면 21번째 청크부터 이어서 임베딩했다(처리 중이던 1개만 다시 계산) |

## 4. 측정값 (MLX backend, 1회)
| 항목 | 값 | 조건 |
|---|---|---|
| 모델 크기 | 1.7 GB (`model.safetensors` 1,782,040,977 bytes) | Qwen3-VL-Embedding-2B-mlx-4bit, revision `99b57b3`, Apache-2.0 |
| 모델 로딩 | 1.1–1.7 s | 디스크 캐시 상태에 따라 |
| 청크 1개 임베딩 | 42–51 s | 30 s 청크, 480p·5 fps 전처리 후, 모델 입력 1 fps·최대 32프레임. 첫 청크 50.8 s, 두 번째 41.6 s |
| 질의 임베딩 | 0.36 s | 텍스트 1건 |
| 유사도 예시 | 관련 질의 0.286 / 무관 질의 0.014 | 발사대 살수 장면 청크 vs "water spraying on a rocket launch tower" / "a cat sleeping on a sofa" |
| 전체 인덱싱 | 63청크 (7개 영상, 약 25분 분량). 재개 실행에서 새 청크 43개에 2,117 s (평균 49.2 s/청크, 분할·전처리 포함) | Apple M1 (GPU 7코어), 16 GB. 정지 화면으로 건너뛴 청크 0 |
| 이미 끝난 인덱스 확인 | 3 s (63청크 재사용) | `scripts/index-media.sh` 재실행 |
| 검색 서비스 기동 | 4.0 s | 인덱스 검증 + 모델 로딩 + warmup 질의 |
| 검색 1건 (top 5) | 0.10–0.22 s | 질의 임베딩 + ChromaDB 조회, 아래 10개 질의 |
| UC01 전체 (브라우저) | 7.6 s | local-ai E2E: 검색 → 결과 화면 → 선택 구간 재생 확인까지. 결과 화면은 템플릿(ADR-010) |

### 4.1 검색 결과 확인 (10개 질의, 영상 단위)
- 방법: 컨택트 시트로 내용을 본 뒤 질의를 직접 작성하고, 그 장면이 있는 영상이 1위인지 봤다. 구간 단위 정답 라벨은 없다.
- 한계: 질의 작성자가 영상을 미리 봤고, 영상이 7개뿐이며 서로 내용이 많이 다르다. 검색 품질 수치로 쓰지 않는다(단계 5 질의 세트로 평가).

| 질의 | 기대 영상 순위 | 1위 점수 |
|---|---|---|
| water spraying onto a rocket launch tower | 1 | 0.349 |
| 발사대에 물을 뿌리는 장면 | 1 | 0.377 |
| hurricane eye seen from space | 1 | 0.487 |
| 우주에서 본 태풍의 눈 | 1 | 0.424 |
| factory roof damaged by a hurricane | 1 | 0.383 |
| 허리케인으로 지붕이 부서진 공장 | 1 | 0.396 |
| large white steam plume from a rocket engine test stand | 1 | 0.325 |
| sandy beach with ocean waves | 1 | 0.292 |
| wetland with a dirt road | 1 | 0.427 |
| white dome building and office buildings from a drone | 1 | 0.373 |

- 관찰: 한국어 질의도 같은 영상·같은 구간대를 1위로 찾았고, 점수는 영어 질의와 비슷했다(0.38–0.42 vs 0.35–0.49).
- 관찰: 상위 결과가 한 영상의 인접 청크로 채워지는 경우가 많다(overlap 5 s). 사용자에게는 같은 장면이 반복되어 보일 수 있다. SentrySearch의 `dedupe_threshold`나 영상별 묶음 표시를 검토한다 [설계 후보].

- 해석 [추정]: 점수의 절대값은 낮다(0.3 전후). 순위 비교에는 쓸 수 있지만 고정 임계값(`minScore`)을 정하려면 질의 세트로 분포를 봐야 한다.
- 청크당 40초 이상이므로 공개 라이브러리 전체(약 25분 분량) 인덱싱은 수십 분이 걸린다. 사내 영상 규모에서는 인덱싱 시간이 주요 제약이 될 수 있다 [확인 필요: 단계 5 측정].

## 5. 이 프로젝트에서의 사용 방식 (ADR-002, ADR-009)
- 설치: `services/sentrysearch-service` optional extra `mlx` (Apple Silicon macOS 전용). `scripts/setup.sh`가 자동으로 포함한다.
- 인덱싱: `scripts/ingest-media.sh local-ai` → `scripts/index-media.sh local-ai [--rebuild]`
  - 결과 DB와 `index-manifest.json`(backend, 모델 이름·지문, 차원, 청크 설정, SentrySearch commit, 수집 설정 지문, 항목별 청크 수)이 `dbPath`에 생긴다.
  - 조건이 하나라도 바뀌면 검색 서비스가 기동을 거부한다. `--rebuild`로만 다시 만든다.
- 검색: sentrysearch-service `provider: sentrysearch, backend: mlx` (`config/embedding/sentrysearch-mlx.yaml`). 기동 시 인덱스 검증 → 모델 로딩 → warmup 질의.

## 6. 추가 확인 사항
- [확인 필요] `local`(torch/CUDA) backend: Linux 기존 설치 환경에서 단계 4에 확인. 이 어댑터는 현재 `mlx`만 허용한다.
- [확인 필요] 청크 길이·overlap·프레임 수가 검색 정확도와 인덱싱 시간에 주는 영향 (단계 5).
- [확인 필요] 한국어 질의 성능: 4.1의 3쌍에서는 영어와 같은 영상을 찾았다. 표본이 작아 질의 세트로 다시 본다(단계 5).
- [확인 필요] 인덱싱 시간: M1에서 영상 1분당 약 2분. 사내 영상 규모와 CUDA 환경에서 측정한다(단계 4·5).
