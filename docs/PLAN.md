# PLAN — 단계별 작업과 진행 상태

상태: ⬜ 대기 · 🔄 진행 · ✅ 완료 · ⛔ 차단

| 단계 | 내용 | 상태 |
|---|---|---|
| 0 | 분석·설계 문서 | ✅ |
| 1 | 저장소 골격·품질 게이트 | ✅ (2026-12-14) |
| 2 | 최소 E2E Baseline (UC01, mock) | ✅ (2026-12-14) |
| 3 | macOS 통합 검증 | ⬜ |
| 4 | Linux 최초 이전 | ⬜ (Linux 정보 필요) |
| 5 | Baseline 측정 | ⬜ |
| 6 | 연구 기능 단계별 확장 | 🔄 UC01 화면 검증 우선 진행 |
| 7 | UC02·UC04·UC08 확장, 통합 비교 | ⬜ |

## 단계 0 — 분석·설계
- [x] macOS 환경 확인
- [x] A2UI·SentrySearch 공식 소스 분석, 버전·commit 기록 (`docs/references/source-analysis-2026-12-14.md`)
- [x] HTTP API 제공 여부 확인 (둘 다 미제공)
- [x] 문서 세트: CLAUDE.md, README.md, docs/*, ADR-001~005
- [x] 모델·추론 엔진 외부 설정화 설계(ADR-006, ARCHITECTURE §10, DEPLOYMENT §2–§5), vLLM·Ollama 문서 분석
- [x] 사용자 검토 및 승인
- [x] A2UI React 커스텀 컴포넌트 등록 방식 확인 (단계 2, `docs/references/a2ui-sdk-verified-2026-12-14.md`). catalog 확장 키(의미 메타데이터)는 단계 6에서 별도 파일로 다룬다.

## 단계 1 — 저장소 골격·품질 게이트
작업: 디렉터리 생성(ARCHITECTURE §11 구조), .gitignore, 도구 버전 고정(`global.json`, `.nvmrc`, `.python-version`), 각 프로젝트 빈 골격, lint/type/test 설정, 아키텍처 검사 규칙, `contracts/` 초안, `scripts/verify.sh`.
완료 조건:
- `scripts/verify.sh` 전체 통과, 일부러 넣은 규칙 위반(순환 참조, 금지 import, 계약 드리프트)이 실패로 검출됨.
검증 명령: `scripts/verify.sh`

결과 (2026-12-14): ✅
- 도구: .NET SDK 10.0.405(`~/.dotnet`), Node 22.24.0, pnpm 12.29.0, uv 0.13.15, Python 3.12.16.
- `scripts/verify.sh` 20개 검사 통과. Harness 테스트 11, sentrysearch-service 4, a2ui-service 6, frontend 3.
- 위반 8종 주입 → 모두 해당 검사에서 실패 확인 → 제거 후 재통과 (ADR-007).
- A2UI 공식 SDK(`@a2ui/react` 0.17.1, `@a2ui/web_core` 0.18.0)가 React 19 + jsdom에서 v1.0 `createSurface`를 렌더링함을 테스트로 확인.
- 계획 대비 변경: ESLint 대신 oxlint, TypeScript 7.0 대신 6.0.x, Harness OpenAPI 드리프트 검사는 단계 2로 이연 (ADR-007).

## 단계 2 — 최소 E2E Baseline
작업: Harness 세션/Generation/SSE/저장, a2ui-service intent/progress/compose(Express)/validate, LLM·임베딩 설정 로더와 기동 검증(ADR-006), sentrysearch-service mock provider, Mock LLM(시나리오), React Renderer + VideoPlayer·VideoResultList, 공개 영상 manifest·다운로드 스크립트.
완료 조건: UC01-R1~R4, R8 Playwright 통과.
검증 명령: `scripts/verify.sh && scripts/e2e.sh mock`

결과 (2026-12-14): ✅
- Playwright(Chromium headless, mock 프로파일): UC01-R1, R2, R3, R4, R8 5건 통과. 영상은 공개 WebM 3개(DEPLOYMENT §7), 검색 결과는 고정 fixture.
- 테스트 수: Harness 55, sentrysearch-service 34, a2ui-service 37, py-common 17, frontend 18 (세부는 verify.sh 출력).
- Harness 통합 테스트에서 이미 확인한 오류 경로: 검색 5xx(`SEARCH_FAILED` + Progress failed), 검색 계약 위반(`SEARCH_RESPONSE_INVALID`), 미발급 matchRef → `fallback_only`, intent 허용 목록 밖, SSE `Last-Event-ID` 재전송, 취소, mock 외 프로파일의 시나리오 거부, 기동 가드(gpu + mock, egress 정책 불일치, 필수 설정 누락).
- 계약: `contracts/harness.openapi.json` 추가, 드리프트 검사 포함(단계 1에서 이연한 항목).
- 설계 변경과 세부 결정: ADR-008 (Fallback UI는 a2ui-service가 생성, Progress 미삭제 등). SDK 확인 사항: `docs/references/a2ui-sdk-verified-2026-12-14.md`.
- 실행 스크립트: `scripts/run-profile.sh`, `scripts/e2e.sh`, 프로파일 설정 `config/profiles/`.
- 남은 항목(단계 3으로): UC01-R5~R7 E2E(Harness 테스트로는 일부 확인), Direct JSON 비교군, 이미지 검색·`/v1/index/stats`, `VideoPlayer.currentTime` 바인딩, 브라우저 SSE 재연결 E2E.

## 단계 3 — macOS 통합 검증
작업: Mock 오류 시나리오, SSE 재연결·중복·순서, 취소, 재시도; `local-ai` 프로파일(Ollama managed + MLX 인덱스로 공개 영상 실제 검색), 재인덱싱 스크립트·index-manifest, 설정 교체 시나리오 테스트(코드 수정 없이 mock↔ollama, mlx 모델 교체).
완료 조건: UC01-R5~R7 및 SSE/취소 테스트 통과, 계약 테스트가 mock·real(MLX) 양쪽 통과.
검증 명령: `scripts/e2e.sh mock && scripts/contract-test.sh local-ai`

진행 (2026-12-14):
- ✅ 선행 작업 1 — 실제 항공 영상과 다중 포맷 재생 (사용자 요구, ADR-009)
  - 테스트 영상을 NASA·Commons 항공 촬영 공개 영상 7개로 교체하고, 7개 컨테이너·코덱 조합 라이브러리를 만든다(DEPLOYMENT §7).
  - 수집 도구(sentrysearch-service): PyAV 검사, 패키지 ffmpeg 변환(하드웨어 가속 없음, 소프트웨어 인코더 허용 목록), `media-manifest.json`과 계약 스키마.
  - Harness: manifest 기동 검증, `/api/media/{matchRef}/sources`·`/{index}`, `MEDIA_NOT_PREPARED`.
  - Frontend: `<source>` 후보 재생, 재생 불가·로드 실패 표시.
  - E2E: Playwright 고정 Chromium(시스템 Chrome 의존 제거). UC01-R3이 7개 포맷 모두에서 디코딩(`videoWidth > 0`)과 구간 시작 이동(±0.5 s)을 확인. `scripts/e2e.sh mock` 5/5 통과.
- ✅ 선행 작업 2 — UI 개선: 다크 테마(`--a2ui-*` 변수), 프로파일 배지와 mock 안내, 진행 단계 표시, 결과 카드(순위·구간·점수 막대), 플레이어 구간 표시·다시 재생, 목록·플레이어 가로 배치(좁은 화면에서 세로).
- 테스트 수: Harness 64, sentrysearch-service 60, a2ui-service 37, py-common 17, frontend 31. `scripts/verify.sh` 통과.
- 관찰: Harness `Cancel_stops_running_generation`이 1회 실패 후 재실행 3회·verify 2회에서 통과했다. 타이밍 의존 가능성이 있어 단계 3 SSE/취소 작업에서 원인을 확인한다.
- ✅ UC01-R5~R7 E2E (mock 시나리오 empty, error:500, LLM malformed). `scripts/e2e.sh mock` 8/8.
- ✅ local-ai 실제 Provider (ADR-010). `scripts/e2e.sh local-ai` 3/3: 실제 검색 → 결과 화면 → 선택 구간 재생, 브라우저 기준 7.6 s.
  - 설치(사용자 승인): SentrySearch `mlx` extra(commit 526c9d0, mlx 0.32.2, mlx-vlm 0.7.2), 임베딩 모델 Qwen3-VL-Embedding-2B-mlx-4bit(rev 99b57b3), Ollama 0.40.22 + qwen3:4b. 모델 목록 `config/models/local-ai.yaml`, `scripts/fetch-models.sh`.
  - 인덱싱 CLI(`scripts/index-media.sh`)와 `index-manifest.json` 불일치 거부, 검색 Provider(sourceRef 복원), Ollama managed Provider, 실제 프로파일 E2E(`frontend/e2e/real.spec.ts`).
  - SentrySearch 사용 기록: `docs/references/sentrysearch-usage-2026-12-14.md`.
  - 테스트 수: Harness 67, sentrysearch-service 70, a2ui-service 48, py-common 17, frontend 31. `scripts/verify.sh` 통과, `scripts/e2e.sh mock` 8/8, `scripts/e2e.sh local-ai` 3/3.
  - 인덱싱: 공개 라이브러리 7개 영상 63청크, 평균 49.2 s/청크(M1). 검색 0.10–0.22 s. 질의 10개(한국어 3개 포함) 모두 기대 영상이 1위(질의를 영상을 보고 작성했으므로 품질 수치 아님).
  - 결과 화면 생성: M1 + qwen3:4b는 1회 476 s에 검증 실패 → `VideoWorkflow:ComposeStrategy` 설정 추가, local-ai는 `fallback_only`. Ollama `contextLength` 필수화(기본 4096에서 프롬프트가 오류 없이 잘리는 문제 발견).
  - 남은 일: Harness `A2uiTimeout`과 LLM 시간 예산의 기동 시 검사, 검색 결과의 인접 청크 중복 표시 검토, SSE 단절·재연결 테스트(단계 3 완료 조건).

## 단계 4 — Linux 최초 이전
작업: `scripts/linux-discovery.sh`(읽기 전용) → 조사 기록 → 재사용/배포 결정(ADR) → gpu 프로파일 기동.
완료 조건: 실제 vLLM + SentrySearch로 UC01 영상 재생, 계약 테스트 real 통과, 가드 테스트 통과.

## 단계 5 — Baseline 측정
완료 조건: BENCHMARK §4 Baseline으로 UC01 질의 세트 N회 결과와 실행 조건 기록.

## 단계 6 — 연구 확장 (RESEARCH §1 순서)
Task Contract → Repair → 의미 Catalog·자동 연계 → 상태·형상 → 하이브리드 → Component Factory. 각 기능은 플래그로 분리하고 ablation 결과를 기록.

### 2026-12-15 · UC01 화면 검증 1차 구현

- Linux 이전에 우선 진행. SDK가 컴파일한 단일 createSurface와 Harness가 발급한 결과를 대조한다. 목록·선택·재생·재검색 연결, 빈 결과 안내를 검사한다. 고정 경로와 한국어 안내 문구를 사용하는 현재 화면 범위로 한정한다.
- 비교 실험은 `VideoTaskContractTests`에서 동일한 점수 변조(0.82 → 0.999)를 주입한다. 플래그를 끄면 0.999가 전송되고 켜면 재검증한 기본 화면에 0.82가 전송된다. 실제 모델의 오류율은 별도 측정 대상이다.
- local-ai에서 허리케인 검색 5건과 두 번째 구간 선택을 확인했다. 당시 화면 구성은 fallback_only였다.

### 2026-12-15 · 동적 화면 생성 우선 진행

- local-ai에 dynamic 전략을 적용했다. Qwen3 4B가 행별 컴포넌트 구성과 순서를 정한다. 목록과 플레이어는 필수이며 점수 비교 차트는 선택이다. 제목과 재검색 영역은 고정한다.
- 같은 해안선 검색에서 영상 우선 세로 배치와 차트 위·목록과 플레이어 아래 배치를 확인했다. 차트 2위를 선택하면 목록과 플레이어가 25~55초 구간으로 바뀌었다.
- 다음 우선순위는 동적 구성의 요청 반영률, 기존 검색 결과를 유지한 화면 재구성과 상태 보존이다. 오류별 부분 수정과 요청 분석 성능은 추후 진행한다.
- (2026-12-16 검토 주) 위 두 배치는 layout 프롬프트의 예시 문장과 같은 요청으로 확인한 것이다. 예시에 없는 요청의 정확도는 아래 측정을 본다.

### 2026-12-16 · Codex 작업 검토·수정 (ADR-011)
- 검토 범위: dynamic 전략, UC01 화면 계약, 점수 차트, 영상 목록·썸네일, 단계별 소요 시간 (2026-12-15 Codex 작업분, 미커밋).
- 수정
  - 썸네일 ffmpeg: 시스템 ffmpeg 대체(`?? "ffmpeg"`)를 없앴다. `Media:FfmpegPath`는 필수이고 기동 시 검증한다(패키지 ffmpeg).
  - 영상 제목: Harness 기본 설정에서 데이터셋 파일 `datasets/public/titles.json`(프로파일 `Media:TitlesFile`)로 옮겼다.
  - 문서: ADR-011을 추가했다. BENCHMARK §4.1에서 dynamic을 baseline과 분리하고, ADR-010·CONTRACTS·DEPLOYMENT를 갱신했다.
  - 화면: 배치 예시 버튼 노출 조건을 프로파일 이름에서 `/api/info.composeStrategy == dynamic`으로 바꿨다. 기본 검색어와 " · 화면 요청:" 구분자를 없앴다.
  - 기타
    - `UI_CONTRACT_INVALID`를 상수와 계약 문서에 등록했다.
    - `EnableTaskContract`를 기본값 없는 필수 설정으로 바꿨다.
    - 라이브러리 id를 manifest 순번에서 sourceRef 해시로 바꿨다.
    - 화면 계약의 빈 결과 검사가 한국어 문구에 의존하지 않도록 했다.
    - E2E R4 경로 노출 검사의 오탐(`library`)을 고쳤다.
    - R4에 썸네일·미리보기 JPEG 검사를 추가했다.
- dynamic 배치 정확도(구현 변경 전 측정): 프롬프트에 없는 요청 35개 중 20개(57%) 일치. P50 1.7 s, 가로 배치를 세로로 쌓는 오류가 주를 이룬다. `docs/benchmark-reports/2026-12-16-uc01-dynamic-layout.md`. 동적 화면 생성 고도화는 별도로 진행한다.
- E2E 실행 환경 문제와 사고
  - 검토 시점에 하루 반 전에 띄운 스택(예전 코드)이 포트를 모두 점유하고 있었다. `e2e.sh`가 그 스택에 붙어, 결과가 최신 코드를 반영하지 못했다.
  - `e2e.sh`는 시작할 때 프로파일 DB(`run/<profile>/harness.db`)를 지웠다. 그래서 2026-12-16 오전 Claude의 local-ai E2E 실행이 기존 local-ai DB와 검색 이력을 삭제했다. 백업이 없어 복구하지 못했다.
  - 재발 방지
    - E2E는 `~/.sentrysearchpoc/e2e/<profile>`에만 DB·로그를 쓴다. 테스트 DB 경로가 그 밖이면 실패한다.
    - 스택은 포트가 하나라도 사용 중이면 시작하지 않는다.
- 결과: `scripts/verify.sh` 통과(Harness 88, sentrysearch-service 70, a2ui-service 57, py-common 17, frontend 38). 최신 코드 E2E: mock 8/8, local-ai 3/3(dynamic).

## 단계 7 — 유즈케이스 확장·통합 비교
UC02 → UC04 → UC08. 각각 USE_CASES 요구사항 E2E 통과 후 비교 실험.

## 확정된 사용자 결정 (2026-12-14)
- 연구 우선순위(RESEARCH §1) 동의.
- Linux에 사내 SentrySearch HTTP 래퍼 없음 → sentrysearch-service Wrapper 구현.
- 현재는 개인 작업: 공개 모델·공개 영상·공개 패키지 사용 가능. 완성 후 사내 시스템(로컬 AI 모델, 사내 영상)으로 **설정 교체만으로** 전환할 수 있어야 함 → ADR-006.
- 테스트 영상은 공개 라이선스 영상으로 확보(DEPLOYMENT §7).

## 미결 사항
1. 단계 3에서 설치: Ollama, SentrySearch(`mlx` extra, commit 고정). ffmpeg는 패키지 포함(ADR-009).
4. [확인 필요] 패키지 FFmpeg(GPL 빌드)의 사내 배포 정책 적합성 (ADR-009).
5. [확인 필요] Linux Chromium의 VP9/Opus 재생 (단계 4).
2. Linux 세부(단계 4 조사로 확인): vLLM 버전·모델·포트·기동 인자, GPU 할당, Docker 가능 여부, 사내 모델 경로.
3. ADR-006 미확인 항목 실측(단계 3·4).

### 2026-12-16 — 검색 목적에 따른 화면 구성 (진행 중)

- [UC01~12 시나리오](SCREEN_SCENARIOS.md)를 첫 화면에 제공한다. UC01에 영상 목록, 단계별 JSON, 검토·상세·점수 비교 화면을 연결했다. UC02~12는 설계 예시다.
- [ADR-012](adr/ADR-012-adaptive-video-review.md) 기준으로 CPU 보조 실행 환경에서 공개 영상 인덱스에 세 질문을 요청해 각 화면 선택을 확인했다. 브라우저에서는 해안선 후보 5건, 검색 JSON, 두 번째 구간 확대를 확인했다. 기본 MLX 환경 전체 E2E 및 별도 질의 세트 평가는 남아 있다.

### 2026-12-16 — 자연어 질문과 비행 기록 (진행 중)

- [ADR-013](adr/ADR-013-flight-series.md). 사용자 첨부가 필요한 예시를 보류했다. 첫 화면은 영상 및 기록 유무에 따라 자연어 질문을 제안한다.
- 별도 시연 환경에서 공개 영상 10개, 102개 구간, 비행 기록 56,697건을 준비했다. 기존 MLX 63개와 같은 모델 가중치로 CPU에서 구간당 4프레임을 추출해 계산한 실험용 39개를 사용했다. 시연 설정의 mlx 표시는 컬렉션 식별자이며 실제 GPU 실행을 의미하지 않는다. 정식 MLX 재인덱싱과 정확도 평가는 남아 있다.
- 주차장 영상 후보, 고도 400m 이상, 차량 기록 누락을 API로 확인했다. 브라우저에서 10초간 최대 상승 구간 재생과 그래프 이동을 확인했다.

### 2026-12-16 — 영상 부품 자동 조합 1차

- [ADR-014](adr/ADR-014-video-component-selection.md)에 따라 부품 4개의 선택 조건과 데이터 연결을 정의했다. 다중 검토와 점수 비교를 함께 지원한다.
- 저장된 주차장 후보 5건과 모의 모델로 화면 구성 API를 호출해 그리드와 점수 차트 동시 생성을 확인했다. 별도 프론트엔드 테스트 사본에서 막대 선택과 카드 확대를 확인했다. 실제 모델을 연결한 전체 검색과 표현별 평가는 남아 있다.

### 2026-12-16 — 복합 조건 검색 실험

[ADR-015](adr/ADR-015-combined-search.md)에서 영상 구간과 비행 기록을 결합했다. 102구간에서 주차장 상승 질문의 후보는 15개, 기록 연결은 14개였다. 장면 정답 라벨로 검증한 정확도는 아직 없다. 다음 실험은 한국어 조건 분해 누락률, 시각 후보 정밀도, 구간 경계를 넘는 상승 시점과 기록 미연결 사례를 평가한다.

## 2026-12-17 후속 질문과 복합 조건 검증

- [x] 같은 세션의 직전 결과 순번 선택, 최고 고도 비교, 앞뒤 구간 확장. [설계](adr/ADR-016-previous-results.md) · [실측](benchmark-reports/2026-12-16-followups.md)
- [ ] 별도 정답 구간으로 장면 오탐과 30초 경계 영향을 측정하고 세부 구간 재검증 효과 비교.

## 2026-12-17 세부 검색 실험

- [x] 별도 12초 인덱스와 기존 장면 후보를 대조하고 [실영상 5건 비교](benchmark-reports/2026-12-17-detail.md).
- [ ] 정답 장면 표본 확대. 기존 1위를 제외할 때 발생하는 수치 순위 손실과 오탐 감소를 함께 측정.

## 2026-12-17 영상 움직임 분석

- [x] 영상 4편을 추가하고 고도와 독립적인 화면 축척 변화 분석 및 [실측 기록 대조](benchmark-reports/2026-12-17-motion.md)를 수행했다.
- [x] 상승·하강·선회를 [SentrySearch에 직접 질의](benchmark-reports/2026-12-17-video-query.md)했다. 선회 정답은 검증하지 않았다.
- [x] [임베딩 사진 수와 Instruct 재판정 비교](benchmark-reports/2026-12-17-instruct.md)를 마쳤다. 상승·하강 사례의 순위가 개선되지 않아 웹 검색에는 적용하지 않았다.
- [ ] 하강 오탐을 줄이기 위해 줌·이동·경사면 대조군과 추적 오차를 분리하고, 다양한 수직 이동 표본을 확보한다.
- [x] [SentrySearch Highlights](adr/ADR-019-highlights.md)를 웹 검색과 연결하고 비행 기록 원본 형식을 영상 목록에 표시했다.
- [x] [비행 품질 비교 실험](benchmark-reports/2026-12-17-flight-quality.md)을 발표용으로 분리하고 웹에서는 정상본과 손상 재현본을 전체 16편에서 각각 검색한다.

## 2026-12-18 · Codex 작업 검토와 배포 묶음 (ADR-021)

- [x] Codex 작업분 검토. `verify.sh` 실패 2건(Harness 서식, sentrysearch-service pyright)을 수정했다.
- [x] OpenAI 호환(vLLM) LLM 어댑터 (external·managed), SentrySearch `local`(CUDA) backend와 장치 검증, Linux `cuda` extra 잠금.
- [x] Harness의 Renderer 정적 파일 제공(`Frontend:StaticRoot`).
- [x] 배포 묶음(`scripts/package.sh`)과 설정 화면 실행기(`deploy/`): `./poc start` → 설정 화면 → 설치 → 수집 → 인덱싱 → 검색 화면.
- [x] Linux x86_64 의존성 130개가 모두 바이너리 wheel로 설치 가능한지 확인(`uv pip install --dry-run --python-platform x86_64-manylinux_2_28`).
- [ ] macOS 묶음 전체 흐름 실측. 새 데이터 폴더, 공개 영상 7개, MLX, Ollama `/v1` 기준. 설정 화면 검사와 설치(25 s)·수집(약 3.5 min)까지 확인했고, 인덱싱(M1 기준 약 50 min)과 검색 화면 전환은 진행 중이다.
- [ ] Linux GPU 장비에서 묶음 실행(단계 4). torch 2.6/CUDA 12.4와 드라이버 호환, local backend 실제 임베딩, 사내 vLLM의 구조화 출력 지원을 확인한다.
- 검토 의견(미수정, 구조 변경이라 별도 결정 필요):
  - Harness Core가 한국어 정규식으로 질문을 해석한다(비행 기록·움직임·드문 장면·직전 결과). LLM 의도 추론과 이중 경로이고 다른 표현이나 영어에 취약하다.
  - 선택형 자료 파일(`Media:FlightIndexFile`·`GyroIndexFile`·`MotionIndexFile`·`VisualEvidenceFile`)을 기동할 때 검증하지 않는다. 형식 오류가 첫 요청에서야 드러난다.
  - `_SelectedStore`가 SentrySearch store의 내부 구조(`collection.query`)를 흉내 낸다. ADR-002의 "공개 함수만 사용" 원칙에서 벗어난다.
