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
| 6 | 연구 기능 단계별 확장 | ⬜ |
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
