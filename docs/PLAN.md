# PLAN — 단계별 작업과 진행 상태

상태: ⬜ 대기 · 🔄 진행 · ✅ 완료 · ⛔ 차단

| 단계 | 내용 | 상태 |
|---|---|---|
| 0 | 분석·설계 문서 | ✅ |
| 1 | 저장소 골격·품질 게이트 | ✅ (2026-12-14) |
| 2 | 최소 E2E Baseline (UC01, mock) | ⬜ |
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
- [ ] A2UI React 커스텀 컴포넌트 등록 가이드 정독, catalog 확장 키 허용 여부 확인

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

## 단계 3 — macOS 통합 검증
작업: Mock 오류 시나리오, SSE 재연결·중복·순서, 취소, 재시도; `local-ai` 프로파일(Ollama managed + MLX 인덱스로 공개 영상 실제 검색), 재인덱싱 스크립트·index-manifest, 설정 교체 시나리오 테스트(코드 수정 없이 mock↔ollama, mlx 모델 교체).
완료 조건: UC01-R5~R7 및 SSE/취소 테스트 통과, 계약 테스트가 mock·real(MLX) 양쪽 통과.
검증 명령: `scripts/e2e.sh mock && scripts/contract-test.sh local-ai`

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
1. 단계 3에서 설치: Ollama, ffmpeg, SentrySearch(`mlx` extra, commit 고정).
2. Linux 세부(단계 4 조사로 확인): vLLM 버전·모델·포트·기동 인자, GPU 할당, Docker 가능 여부, 사내 모델 경로.
3. ADR-006 미확인 항목 실측(단계 3·4).
