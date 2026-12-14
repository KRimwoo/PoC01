# SentrySearchPoc — A2UI 기반 영상 검색·분석 특화 동적 UI 플랫폼

지상통제장치의 시험·교육·운용 분석 업무를 위해 **SentrySearch 영상 검색**과 **A2UI 동적 UI**를 결합한 연구용 End-to-End 프로토타입이다. 기본 구현(Baseline)과 자체 확장 구현(Extended)을 같은 조건에서 비교해 개선 효과를 정량 검증하는 것이 목표다.

> 현재 상태: **단계 1 완료** (저장소 골격과 품질 게이트). 다음은 단계 2 (UC01 최소 E2E). 진행 상황은 [docs/PLAN.md](docs/PLAN.md) 참조.

## 구성
```
Browser (React + @a2ui/react)
   │ REST + SSE
Core Harness (ASP.NET Core)
   ├─ HTTP → a2ui-service (Python FastAPI + a2ui-agent-sdk) ── OpenAI 호환 API → vLLM / Mock LLM
   └─ HTTP → sentrysearch-service (Python FastAPI + SentrySearch 모듈, mock | mlx | cuda)
```

## 문서
| 문서 | 내용 |
|---|---|
| [PROJECT_BRIEF.md](PROJECT_BRIEF.md) | 원 요구사항 |
| [CLAUDE.md](CLAUDE.md) | 핵심 개발 규칙, 완료 조건 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 모듈 구조, 시퀀스, 책임, 의존성 |
| [docs/CONTRACTS.md](docs/CONTRACTS.md) | HTTP/SSE, 서비스, Catalog, Action, 상태 규격 |
| [docs/USE_CASES.md](docs/USE_CASES.md) | 업무별 요구사항과 검증 조건 |
| [docs/RESEARCH.md](docs/RESEARCH.md) | 연구 가설, 선행연구 조사 계획 |
| [docs/PLAN.md](docs/PLAN.md) | 단계별 작업, 완료 기준, 진행 상태 |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | 비교 실험 설계, 지표 |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | 실행환경 프로파일, macOS→Linux 이전 절차 |
| [docs/adr/](docs/adr/) | 기술 의사결정 기록 (ADR-001~007) |
| [docs/references/](docs/references/) | 공식 소스 분석 기록, 출처 |

## 실행 프로파일
| 프로파일 | LLM | 영상 검색 | 환경 |
|---|---|---|---|
| `mock` | Mock LLM | sentrysearch-service (mock) | macOS / Linux / CI |
| `local-ai` | 경량 로컬 LLM (선택) | sentrysearch-service (MLX, 공개 샘플 영상) | macOS Apple Silicon |
| `gpu` | vLLM (기존 서버 재사용 또는 직접 기동) | sentrysearch-service (CUDA, 사내 모델 경로) | Linux GPU |

모델과 추론 엔진은 `config/llm/`, `config/embedding/` 설정 파일로 교체하며 코드 수정은 필요 없다([ADR-006](docs/adr/ADR-006-model-engine-configuration.md)).

## 실행 방법
```bash
scripts/setup.sh             # 의존성 설치 (lockfile 기준, lockfile 갱신 안 함)
scripts/verify.sh            # 통합 검증: 빌드·린트·포맷·타입·테스트·아키텍처·계약 드리프트
scripts/export-contracts.sh  # API 변경 후 contracts/ 갱신 (Harness, 두 Python 서비스)
scripts/fetch-public-videos.sh   # 공개 항공 영상 다운로드·해시 검증 (~/.sentrysearchpoc/downloads)
scripts/build-video-library.sh --library-root ~/.sentrysearchpoc/library   # 다중 포맷 테스트 라이브러리
scripts/ingest-media.sh mock     # 수집: 재생본·인덱스 사본·media-manifest.json (Harness 기동 전 필수, ADR-009)
scripts/run-profile.sh mock      # 전체 기동 (sentrysearch-service, a2ui-service, Harness, Vite). Ctrl-C로 종료
scripts/e2e.sh mock              # 내려받기·라이브러리·수집 → 전체 기동 → Playwright E2E (UC01 수용 기준)
```
- 프로파일 설정: `config/profiles/<profile>.env`. `mock.env`만 저장소에 있고, `local-ai`·`gpu`는 `.env.example`을 복사해 채운다.
- mock 시나리오는 URL 쿼리로 지정한다: `http://127.0.0.1:15173/?search=empty&llm=malformed` (CONTRACTS §2.1, §3.1).
- 로그: `~/.sentrysearchpoc/run/<profile>/logs/`.

## 필요 도구
| 도구 | 버전 | 비고 |
|---|---|---|
| .NET SDK | 10.0.x (`harness/global.json`) | `DOTNET_ROOT` 또는 `~/.dotnet` 또는 표준 위치에서 자동 탐색 |
| Node | 22 이상 | 기본 node가 22 미만이면 `NODE22_HOME` 또는 Homebrew `node@22` 탐색 |
| pnpm | 12.x | |
| uv | 0.13.x | Python 3.12 자동 관리 |
| Ollama | — | 단계 3(local-ai 프로파일)부터 필요 |
| ffmpeg | — | 설치하지 않는다. sentrysearch-service 패키지(PyAV, imageio-ffmpeg)에 포함 (ADR-009) |

도구 탐색 로직: `scripts/lib/toolchain.sh`.

## 데이터 정책
실제 시험영상, 내부 로그, 비밀정보, 모델 가중치, 실행 산출물은 Git에 등록하지 않는다. 초기에는 합성 데이터와 공개 자료만 사용한다.
