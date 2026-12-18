# SentrySearch PoC 실행 묶음

영상 폴더와 모델 경로만 지정하면 브라우저에서 자연어로 영상 구간을 검색하는 연구용 프로토타입입니다.

## 필요한 것

| 항목 | 설명 |
|---|---|
| 운영체제 | Linux x86_64 (묶음 이름의 대상과 같아야 함) |
| GPU | NVIDIA GPU + 드라이버 (CUDA 12.4 런타임을 쓰는 torch 2.6이 동작하는 드라이버) |
| 인터넷 | 첫 실행 때 uv, Python 3.12, 파이썬 패키지(약 5GB, torch 포함)를 받습니다 |
| 명령 | `bash`, `curl`, `git` (SentrySearch를 고정 commit으로 GitHub에서 받음) |
| 임베딩 모델 | Qwen3-VL-Embedding 모델 폴더 (예: Qwen3-VL-Embedding-2B, `config.json` 포함). 자동으로 내려받지 않습니다 |
| 생성형 LLM | 둘 중 하나: ① 이미 실행 중인 OpenAI 호환 서버(vLLM 등) 주소와 모델 이름, ② 모델 폴더(예: Qwen3-4B)와 기존에 설치된 `vllm` 실행 파일 |

이 폴더 밖에는 아무것도 설치하지 않습니다. 시스템에 이미 설치된 SentrySearch, A2UI, vLLM 환경은 읽거나 바꾸지 않습니다(직접 실행 방식에서 지정한 `vllm` 실행 파일만 호출).

## 실행

```bash
tar xzf sentrysearch-poc-linux-x86_64-*.tar.gz
cd sentrysearch-poc-linux-x86_64
./poc start
```

1. 터미널에 `설정 화면: http://127.0.0.1:8080/?token=…` 주소가 나옵니다. 브라우저로 엽니다.
   - 다른 PC에서 접속하려면 `./poc start --host 0.0.0.0`으로 실행하고 주소의 호스트를 서버 주소로 바꿉니다.
2. 영상 폴더, 데이터 폴더, 임베딩 모델 폴더, LLM을 입력하고 **경로·연결 확인**을 누릅니다. 영상 개수, 모델 종류, LLM 모델 목록이 표시됩니다.
3. **저장하고 시작**을 누르면 설치 → 수집(브라우저 재생본 생성) → 인덱싱 → 서비스 기동이 진행되고, 끝나면 검색 화면으로 넘어갑니다.

설정은 `poc.toml`에 저장됩니다. 다음부터 `./poc start`는 설정 화면 없이 바로 시작합니다. 새 영상은 시작할 때 추가로 수집·인덱싱됩니다.

| 명령 | 설명 |
|---|---|
| `./poc start` | 시작. 설정이 없거나 틀리면 설정 화면부터 |
| `./poc setup` | 설정 화면을 다시 엽니다 |
| `./poc check` | 설정만 검사 |
| `./poc index [--rebuild]` | 수집·인덱싱만. 모델이나 구간 설정을 바꿨다면 `--rebuild` |
| `./poc start --skip-index` | 이미 인덱싱했으면 수집·인덱싱을 건너뜁니다 |

종료는 `Ctrl-C`입니다. 실행기가 띄운 프로세스(내부 서비스 2개, 화면 서버, 직접 실행한 vLLM)만 정리합니다.

## 데이터 폴더

| 경로 | 내용 |
|---|---|
| `media-work/` | 브라우저 재생본(VP9 WebM)과 인덱스용 사본 |
| `index/` | 검색 인덱스(ChromaDB)와 `index-manifest.json` |
| `harness.db` | 검색 이력 |
| `logs/` | `install.log`, `ingest.log`, `index.log`, 서비스별 로그 |
| `generated/` | `poc.toml`에서 만든 서비스 설정 |

## 시간이 걸리는 부분

- 첫 설치: 패키지 다운로드(torch 포함 약 5GB).
- 수집: 브라우저에서 바로 재생할 수 없는 영상은 CPU로 VP9 재생본을 만듭니다. 영상이 많으면 오래 걸립니다.
- 인덱싱: 영상을 30초 구간으로 나눠 GPU로 임베딩합니다.

## 문제 해결

- 시작하지 않으면 데이터 폴더 `logs/`의 해당 로그 마지막 줄을 확인합니다.
- `expectedDevice=cuda인데 실제 장치는 cpu`: torch가 GPU를 찾지 못했습니다. `nvidia-smi`와 드라이버 버전을 확인합니다.
- `서버에 모델이 없다`: LLM 모델 이름을 서버에 등록된 이름(`/v1/models`)과 같게 입력합니다.
