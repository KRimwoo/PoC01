# ADR-007: 개발 도구 버전과 품질 게이트 구성

- 상태: 승인 (2026-12-14, 단계 1)

## 배경
단계 1에서 저장소 골격과 자동 검사를 구성했다. 계획(ARCHITECTURE §7, 기술 스택 후보)과 다르게 결정한 항목과, 그 근거가 된 실측 사실을 기록한다.

## 결정
| 항목 | 결정 | 근거 |
|---|---|---|
| .NET | **.NET 10 LTS** (SDK 10.0.405, `global.json` 고정, `rollForward: latestFeature`). ASP.NET 패키지는 10.0.x | .NET 11(11.0.1)이 이미 나왔지만 STS다. 사내 이전 후 장기 유지를 고려해 LTS를 선택했다 |
| .NET 설치 위치 | `~/.dotnet` (Microsoft `dotnet-install.sh`, sudo 불필요) | 기존 .NET 7(`/usr/local/share/dotnet`)은 변경하지 않는다. `scripts/lib/toolchain.sh`가 SDK 10을 찾아 PATH에 등록한다 |
| Node | Node 22 (Homebrew `node@22`, keg-only) | 기존 Node 20(`/usr/local/bin`)은 변경하지 않는다. `toolchain.sh`가 22 이상을 찾는다(`NODE22_HOME`으로 지정 가능) |
| 프론트엔드 린터 | **oxlint** (Vite 템플릿 기본값). 계획에 있던 ESLint는 쓰지 않음 | 네트워크 호출 경계는 린터 규칙 대신 소스 스캔 테스트(`tests/architecture/networkBoundary.test.ts`)로 강제한다 |
| TypeScript | **6.0.x 고정** (템플릿 기본값 7.0.2에서 내림) | dependency-cruiser 18.9.1이 TypeScript 7.0의 API를 지원하지 않는다(7.1 이상 또는 6 이하 필요). 이 상태에서는 TS 소스를 분석하지 못한 채 경고만 내고 통과하므로 의존성 규칙이 무력화된다. 7.1 지원 확인 후 재검토한다 |
| Python 테스트 클라이언트 | `httpx2` (`httpx` 대신) | 현재 Starlette가 `httpx` 기반 TestClient를 deprecated 처리했다. `httpx`를 쓰면 pyright strict에서 TestClient 타입을 알 수 없게 된다 |
| Python | 3.12 (uv 관리), 두 서비스 모두 `>=3.12,<3.13` | SentrySearch가 3.11–3.12만 지원한다. 두 서비스를 같은 버전으로 맞췄다 |
| 계약 관리 방식 | code-first: FastAPI 구현에서 OpenAPI를 생성해 `contracts/`에 커밋하고, 테스트가 드리프트를 검사 | 손으로 쓴 스키마와 생성된 스키마를 비교하는 방식보다 덜 깨진다. Harness API 계약은 단계 2에서 추가했다: `/openapi/v1.json`을 정규화해 `contracts/harness.openapi.json`과 비교(xUnit `ContractDriftTests`) |

## 품질 게이트 (`scripts/verify.sh`)
| 영역 | 검사 |
|---|---|
| Harness | locked restore, build(경고=오류, `AnalysisLevel latest-recommended`), `dotnet format` 검증, xUnit(단위·통합·NetArchTest) |
| Python 서비스 | `uv lock --check`, ruff lint·format, pyright strict, import-linter(계층), pytest(계약 드리프트, 외부 모듈 import 위치) |
| 프론트엔드 | `tsc -b`(strict, `noUncheckedIndexedAccess` 등), oxlint, dependency-cruiser(순환, SDK 격리, API 클라이언트 단방향, 외부 디렉터리 import 금지), vitest(A2UI SDK 렌더링 확인, 네트워크 경계) |

## 위반 검출 확인 (2026-12-14)
의도적인 위반을 넣고 `verify.sh`를 실행해, 각 위반이 해당 검사에서 실패하는지 확인했다. 확인 후 위반은 제거했다.

| 주입한 위반 | 검출한 검사 |
|---|---|
| 공통 코드(`Harness.Core.Generations`)가 `Harness.Core.Video` 참조 | NetArchTest `Common_platform_code_does_not_depend_on_video_specific_code` |
| Harness 본 코드에 `MockSearchClient` | NetArchTest `Production_assemblies_contain_no_mock_or_fake_types` |
| Python domain → api import | import-linter `Layered architecture BROKEN` |
| 어댑터 밖에서 `import sentrysearch.search` | pytest import 경계, pyright |
| OpenAPI 계약 변경(드리프트) | pytest `test_openapi_matches_committed_contract` |
| `src/` 순환 import | dependency-cruiser `no-circular` |
| `src/a2ui/` 밖에서 `@a2ui/react` import | dependency-cruiser `a2ui-sdk-only-in-adapter` |
| `src/api/` 밖에서 `fetch` | vitest `network boundary` |

발견된 한계: C# `const` 값은 사용처에 인라인되어 IL에 참조가 남지 않으므로 NetArchTest가 의존을 검출하지 못한다. 그래서 계층 경계를 넘어 공유되는 값은 `static readonly`로 선언한다(`VideoTasks.Search`).

## 결과
- 도구 경로를 머신별로 하드코딩하지 않는다. Linux에서는 `DOTNET_ROOT`, `NODE22_HOME` 또는 PATH로 해결한다.
- CI는 아직 없다(원격 저장소 미생성). 사내 이전 시 CI에서 `scripts/setup.sh && scripts/verify.sh`를 실행한다.
