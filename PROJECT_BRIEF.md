# A2UI 기반 영상 검색·분석 특화 동적 UI 플랫폼

## 1. 프로젝트 목적

SentrySearch 기반 영상 검색과 A2UI 기반 동적 UI를 결합하여 지상통제장치의 시험·교육·운용 분석 업무를 지원하는 연구용 End-to-End 프로토타입을 개발한다.

단순 오픈소스 연동을 넘어 A2UI의 기술적 가치와 한계를 분석하고, 업무 의미 및 제약조건 기반의 검증형 동적 UI 구성 기술을 개발한다. 기본 구현체(Baseline)와 자체 확장 구현체를 비교하여 개선 효과를 정량적으로 검증하고, 향후 다른 AI 서비스에도 확장 가능한 공통 플랫폼을 확보한다.

## 2. 기반 기술 및 조사 대상

- A2UI: https://github.com/a2ui-project/a2ui
- 공식 문서: https://a2ui.org/
- SentrySearch: https://github.com/ssrajadh/sentrysearch
- vLLM: https://github.com/vllm-project/vllm

공식 문서와 실제 소스코드를 분석하여 버전, 실행환경, API, Renderer/Agent SDK, Compiler, Catalog, 데이터 바인딩, 생성 형식, 검증 및 수정 기능을 확인한다. 공식 기능과 자체 개발 기능을 구분하고, 확인되지 않은 기능을 가정하지 않는다. 분석한 버전 및 commit을 기록한다.

## 3. 개발 및 실행환경

| 구분 | macOS 개발환경 | Linux GPU 실행환경 |
|---|---|---|
| 장비 | MacBook Air | GPU 할당 컴퓨터 |
| 개발 | Claude Code | 동일 저장소 Clone/Pull |
| 플랫폼 | 실제 Renderer, Harness, Plugin | 동일 코드 |
| LLM | Mock, 선택적으로 경량 로컬 모델 | 실제 vLLM |
| 영상 검색 | Mock API 및 샘플 영상 | 기존 SentrySearch |
| 검증 | 기능·통합·회귀 테스트 | 실제 연동 및 성능 평가 |

- Linux에는 SentrySearch 및 A2UI 관련 환경이 이미 설치되어 있다. 기존 환경을 조사하고 재사용하며 승인 없이 변경하지 않는다.
- LLM Provider 및 Video Search Provider를 교체 가능하게 설계한다. Mock은 정상·빈 결과·지연·오류·잘못된 생성 결과를 재현한다.
- Mock, 선택적 Local AI, GPU 실행 프로파일을 검토한다. 실제 환경에서 Mock으로 묵시적으로 대체하지 않는다.
- macOS/Linux 및 ARM64/x86-64 차이를 고려하고 CUDA 의존성을 격리한다. 서비스 주소, 모델명, 포트, 경로는 설정으로 관리한다.
- SDK 및 패키지 버전 고정, lockfile, 환경설정 템플릿, 설치·실행·검증 스크립트를 제공한다. Docker Compose는 기존 Linux 서비스 및 GPU 할당 방식과 호환될 때 채택한다.
- Git을 통한 이전을 목표로 하되 외부 GitHub 및 Claude Code 사용은 사내 보안 정책을 준수한다. 실제 시험영상, 내부 로그, 비밀정보, 모델 가중치 및 실행 산출물은 Git에 등록하지 않는다. 초기에는 합성 데이터와 공개 자료만 사용한다.

## 4. 전체 시스템 구성 및 책임

| 모듈 | 책임 |
|---|---|
| Web Core Renderer | 사용자 입력, HTTP/SSE, A2UI SDK 연동, 컴포넌트 등록, 화면·사용자 상태, Action 처리, Debug Inspector |
| Core Harness | 세션·권한·입력 검증, Generation 관리, 업무 실행 제어, Plugin 호출, 결과 검증·정규화, SSE, 상태 저장 |
| A2UI Service Plugin | 의도 분석, Catalog 기반 Prompt, LLM 추론, UI 생성·컴파일·검증·수정, 자체 생성 최적화 |
| SentrySearch Service Plugin | 검색 API Adapter, 요청·응답 변환, 영상 참조 관리, Mock/Real Provider |
| Benchmark Framework | 기능·업무 적합성·성능·재현성 비교 평가 |

Renderer는 SentrySearch를 직접 호출하지 않는다. Harness가 서비스 실행을 제어한다. 공통 플랫폼과 영상 검색 특화 기능을 분리한다. 초기에는 단일 저장소와 최소한의 프로세스 구성을 우선 검토하며 불필요한 분산 구조를 피한다.

## 5. 기존 제안 처리 시퀀스

다음은 기존 설계 가설이며 실제 SDK 및 API 분석에 따라 수정할 수 있다.

1. 사용자가 Web Core Renderer에 자연어 요청을 입력한다.
2. Renderer가 HTTP POST로 Core Harness에 전달한다.
3. Harness가 세션, Catalog, 입력, 권한 범위를 검증하고 generationId를 발급한다.
4. 승인된 요청 문맥을 A2UI Plugin에 전달한다.
5. Plugin이 vLLM에 제한된 문맥과 구조화된 응답 규격을 제공하여 Workflow, 검색어, 정렬 조건 등을 추론한다.
6. 구조화된 의도 후보를 Harness에 반환한다. Harness가 실행 조건을 검증한다.
7. Harness가 Progress Surface 구성을 요청한다. Plugin은 고정 템플릿을 SDK로 컴파일·검증한다.
8. Harness가 SSE로 Generation 시작 및 Progress Surface 메시지를 전달한다.
9. Harness가 video.search.v1 업무를 SentrySearch Plugin에 요청한다. Plugin은 실제 검색 API를 호출한다.
10. Harness가 검색 결과 상태, 필드, 시간 범위 등을 검증하고 정규화하며 matchRef를 발급한다.
11. 검증된 최소 결과와 Catalog를 A2UI Plugin에 전달한다.
12. Plugin이 vLLM에 UI 구성 표현(Express 등 실제 지원 형식)을 요청한다.
13. SDK를 통해 파싱·컴파일·검증한다. 오류 발생 시 제한된 수정 및 재검증을 수행한다.
14. 최종 UI 메시지 및 실행 상태를 저장한다.
15. SSE로 검증된 UI 메시지 및 Generation 완료 이벤트를 전달한다.
16. Renderer가 화면을 갱신하고 후속 사용자 Action을 처리한다.

Generation은 프로젝트 자체의 요청 실행 관리 단위이고 Surface는 A2UI의 논리적 화면 단위다. 각각의 생명주기, ID, 종료 조건, 취소, 동시 요청, SSE 재연결·중복·순서·복구 정책을 설계한다. 모델 스트리밍과 브라우저 메시지 스트리밍을 구분하고, 검증 완료 후 전달하는 방식과 점진적 전달 방식의 장단점을 검토한다.

## 6. 적용 유즈케이스

| ID | 업무 | 주요 기능 및 UI |
|---|---|---|
| UC01 | 과거 비행영상 검색 | 자연어 검색, 결과 목록, 영상 재생 |
| UC02 | 유사 상황 검색 | 기준 이미지, 유사 사례, 영상 비교 |
| UC03 | 장비 이상현상 검색 | 영상 끊김·깨짐·비정상 표시 구간, 타임라인 |
| UC04 | 비행 후 디브리핑 | 주요 장면 선별, 이벤트, 요약 |
| UC05 | 운용 절차 교육 | 초기 설정·이륙 준비·회수 절차별 영상 |
| UC06 | 운용자 조작 이력 확인 | 특정 조작·경고 관련 장면과 이벤트 |
| UC07 | 비행시험 절차 검증 | 시험절차서 항목, 체크리스트, 근거 영상 |
| UC08 | 영상-로그 연계 분석 | 영상, 시스템 로그, 이벤트, 공통 시간축 |
| UC09 | 교육 훈련 평가 지원 | 교육생·표준 영상 비교, 평가 및 피드백 |
| UC10 | 시험 결과 보고서 자동 작성 | 검토사항, 근거 영상, 점검 권고, 보고서 초안 |
| UC11 | 실시간 유사상황 참고 검색 | 현재 화면, 유사 과거 사례, 참고 정보 |
| UC12 | 교대·인수인계 브리핑 | 중요 이벤트, 관련 영상, 미확인 사항 |

초기에는 UC01을 실제 End-to-End로 구현하고 UC02, UC04, UC08을 우선 확장한다. SentrySearch의 실제 지원 기능과 추가 분석 서비스가 필요한 기능을 구분한다. 검색된 영상만으로 운용자의 인지 여부나 시험 합격 여부를 단정하지 않는다. UC11은 기존 운용·안전 관련 고정 UI와 분리된 참고 영역으로 설계한다.

컴포넌트 후보: VideoPlayer, VideoResultList, VideoComparison, ImageReference, EventTimeline, SharedTimeController, TelemetryChart, EventLogTable, ProcedureChecklist, EvidenceCard, SummaryPanel, ReportEditor.

## 7. 자체 기술 연구 방향

아래 항목은 확정된 구현 명세가 아니라 검증할 연구 가설이다. 기존 A2UI 및 선행연구의 지원 범위와 비교하여 우선순위를 결정한다.

### 7.1 의미 기반 Component Catalog

기존 컴포넌트 규격에 Capability, 필요 데이터 및 의미, 적용 업무, 호환 관계, 입력·출력 이벤트, 단위, 업무·자원 제약조건을 추가하는 확장 메타데이터를 검토한다. 업무별 컴포넌트 후보 자동 선정 및 Catalog Pruning에 활용한다. 초기에는 JSON과 규칙 기반 구현을 우선 검토하고 온톨로지는 필요성이 입증될 때 확장한다.

### 7.2 AI Component Factory

업무 요구사항, API, ICD, 데이터 명세를 기반으로 기존 컴포넌트 재사용 여부를 판단하고 Component 코드, Catalog, Semantic Metadata, 테스트 및 사용 예제 초안을 생성한다. 개발 단계에서 빌드·정적 분석·테스트·개발자 승인 후 등록한다. 운용 중 임의의 생성 코드를 직접 실행하지 않는다.

### 7.3 Task Contract 기반 업무 적합성 검증

형식적으로 유효한 UI가 실제 업무에도 적합한지 검증한다. Syntax/Schema/Structural 검증과 Semantic/Task/Behavioral 검증을 구분한다.

예: 영상-로그 연계 분석은 VideoPlayback, LogVisualization, TimeSynchronization 기능과 유효한 근거 참조, 호환 가능한 시간 기준, 실제 연계 동작을 요구한다. Task Contract와 독립 평가 기준을 정의하고 기능 누락·잘못된 데이터·연결 오류를 검출한다.

### 7.4 의미 기반 컴포넌트 자동 연계

컴포넌트의 입력·출력 이벤트 및 데이터 의미를 기반으로 연결을 자동 구성한다. 예: VideoPlayer 재생 위치 → Shared Analysis Context → TelemetryChart 시간 커서 및 EventLogTable 선택 상태. 타입·단위·시간 기준·참조 관계를 검증한다. 기존 A2UI 데이터 바인딩과의 차별성을 확인한다.

### 7.5 하이브리드 UI 생성

두 가지 관점에서 검토한다.

- 화면 구조: 고정 Shell·필수 기능과 동적 Surface 혼합.
- 생성 전략: Template/Cache, Rule-based, Decision Model, Generative Model 중 업무 복잡도·중요도·응답시간·데이터 특성에 따라 선택.

공통 A2UI 표현으로 수렴하도록 설계하고, Direct JSON과 Express 등 실제 지원 형식 및 생성 전략의 차이를 분석한다. 모델 교체와 생성 표현 교체를 구분한다.

### 7.6 생성·검증·수정 루프 최적화

- Context-Aware Catalog Pruning: 필요한 컴포넌트 명세만 제공하되 필수 기능 누락 방지.
- Semantic UI Cache: 동일 업무 구조 재사용, 데이터·권한·Catalog 버전 분리 및 검증.
- Constrained Generation: 허용 문법, 타입, 참조 범위 내 생성.
- Structured Error Feedback: 오류 위치·유형·허용 값·영향 범위 전달.
- Adaptive Repair: 의미 보존 가능한 규칙 수정, 부분 재생성, 전체 재생성, 제한된 재시도 및 Fallback/Reject 선택.

수정 후 전체 정합성을 재검증하고 존재하지 않는 근거 참조를 임의로 다른 참조로 대체하지 않는다. SDK가 이미 지원하는 기능은 재사용한다.

### 7.7 동적 UI 실행 및 형상 관리

UI Event Sourcing, Revision, Snapshot/Replay, Catalog·Renderer 버전, 데이터 참조, 검증 결과 및 사용자 상태를 관리한다. Semantic Diff 및 State Reconciliation을 통해 화면 변경 후 동일 영상의 재생 위치, 선택 상태, 그래프 확대 범위, 입력값을 보존한다. 데이터 대상이 변경되면 호환성을 확인한다. Incremental UI Composition과 Resource-Aware UI(영상 디코딩, 그래프 부하 등)를 검토한다. 재현에 필요한 데이터 버전 및 접근 권한을 고려한다.

## 8. 기술 스택 후보

- Frontend: React, TypeScript, Vite, 공식 A2UI Renderer SDK
- Core Harness: C#, ASP.NET Core
- A2UI Plugin: 공식 Agent SDK 지원 언어 분석 후 결정
- SentrySearch Plugin: C# API Adapter 우선 검토
- Database: SQLite
- 통신: HTTP REST, SSE
- 테스트: Vitest, Testing Library, Playwright, xUnit, ASP.NET Core Integration Test
- 아키텍처 검사: dependency-cruiser, NetArchTest 등
- 실행환경: Docker Compose 검토

모두 설계 후보이며 실제 호환성 및 복잡도를 근거로 선택한다. 공식 SDK를 불필요하게 재구현하지 않는다.

## 9. 설계 제약 및 자동화 검증

문서 지침에만 의존하지 않고 가능한 제약을 코드와 자동화 검사로 강제한다.

- TypeScript Strict Mode, C# Nullable Reference Types 및 적절한 경고 정책.
- 모듈 의존성 방향, 순환 참조 금지, UI의 직접 서비스 호출 방지.
- 컴포넌트 구현과 Catalog 규격 일치, API Contract 및 Schema 검증.
- Generation/Surface 상태 전이, 사용자 Action 및 참조 권한 검증.
- Mock 구현의 실제 환경 오사용 방지.
- Unit, Component, Contract, Integration, Architecture, E2E 테스트.
- 정상·빈 결과·잘못된 생성·서비스 실패·SSE 단절·중복·취소·재시도·복원 테스트.

컴파일 단계에서 가능한 검사를 강제하고, 나머지는 정적 분석·빌드·CI·런타임 검증으로 구분한다. 외부에서 들어오는 JSON은 컴파일 타임 타입 검사만으로 보장되지 않으므로 런타임 검증을 수행한다. 통합 검증 명령을 제공하고 실패 시 빌드 또는 CI를 실패 처리한다.

## 10. 정량 평가 및 선행연구

동일 데이터·요청·모델·실행 조건에서 Baseline과 Extended를 비교한다. 연구 기능을 개별적으로 활성화/비활성화하여 효과를 분리하고, 반복 실험 및 실패 사례를 기록한다. Mock 성능과 실제 GPU 성능을 구분한다.

| 연구 영역 | 주요 지표 |
|---|---|
| Component Factory | 개발시간, 수정량, 독립 테스트 통과율 |
| Semantic Catalog | 컴포넌트 선택 정확도, 필수 기능 누락률, 입력 토큰 |
| 업무 적합성 | 업무 적합률, 위반 검출률, 실제 기능 테스트 통과율 |
| 자동 연계 | 연계 성공률, 잘못된 연결 검출률, 시간 동기화 오차 |
| 하이브리드 생성 | LLM 호출 횟수, 토큰, 최초 UI 및 사용 가능 UI까지 시간, P95 |
| 수정 최적화 | 최초 생성 성공률, 수정 성공률, 재시도, 회귀 오류, 수정 비용 |
| 화면 상태·형상 | 상태 보존율, 복원 정확도 및 시간 |
| 자원 최적화 | CPU·메모리, 렌더링 시간, 영상 프레임 손실 |

업무 적합성은 자체 Validator의 통과 여부만으로 평가하지 않고 독립적으로 정의한 요구사항과 실제 상호작용 테스트를 기준으로 평가한다. 검색 엔진 자체의 Recall@K 등 검색 성능과 UI 플랫폼 성능을 분리한다. 측정하지 않은 수치를 결과로 제시하지 않는다.

선행연구 조사 분야: Model-Based UI, Adaptive UI, Task Model/ConcurTaskTrees, CAMELEON, SUPPLE, Constraint-Based UI Generation, Semantic Component Composition, Generative UI, Constrained Decoding, Incremental Rendering, Event Sourcing, State Reconciliation, Task-Based Usability Evaluation.

공식 자료와 논문의 제목, 저자, 연도, URL/DOI, 실제 기여, 한계, 본 연구와의 관계를 기록한다. 원문 확인 여부를 명시하고 검증되지 않은 신규성을 주장하지 않는다.

## 11. 개발 순서 및 완료 기준

1. 환경·공식 소스 분석 및 설계: SDK/API 지원 범위와 미확인 사항 기록.
2. 프로젝트 기반 및 품질 검사: 빌드·테스트·의존성 검사 자동화.
3. 최소 End-to-End Baseline: 실제 Harness/Plugin/Renderer와 Mock LLM·Search로 요청→Progress→검색→검증→화면→Action 동작.
4. MacBook 통합 검증: 정상 및 오류 시나리오, 재현 가능한 실행 스크립트.
5. Linux 최초 이전: 기존 서비스 버전·API·GPU 할당 확인, 실제 SentrySearch/vLLM 연동, UC01 영상 재생.
6. Baseline 측정: 동일 조건 비교에 필요한 데이터와 평가 결과 확보.
7. 자체 기술 단계별 확장: 업무 적합성, 의미 Catalog·자동 연계, 상태·형상 관리, 생성·수정 최적화, Component Factory 순서를 검토.
8. 통합 비교 실험 및 추가 유즈케이스 확장.

자체 기술 전체를 구현한 뒤 Linux로 이전하지 않는다. 최소 기능 완성 시 실제 연동을 먼저 검증하고 이후 macOS 개발과 Linux 평가를 반복한다.

## 12. Claude Code 최초 수행 요청

현재는 Plan Mode에서 분석 및 설계만 수행한다. 애플리케이션 구현, 의존성 설치, 외부 서비스 변경, 원격 저장소 생성은 승인 전 수행하지 않는다. 필요한 소스 접근이 불가능하면 그 사실과 확인 방법을 기록한다.

- 현재 MacBook 환경 확인 및 공식 A2UI/SentrySearch 소스·문서 분석.
- 기존 시퀀스 타당성, SDK 재사용 범위, 실제 API 및 버전 확인.
- 전체 아키텍처, 모듈 책임, 인터페이스, Mock/Real 교체 구조 설계.
- macOS/Linux 이전 및 기존 서비스 재사용 방안 설계.
- 기술 스택, 디렉터리, 의존성 규칙, 자동화 검사, 테스트 전략 선정.
- 선행연구 조사 계획, Baseline 및 정량 비교 방법 설계.
- 단계별 구현 계획과 각 단계의 완료 조건·검증 명령 제시.

계획 검토 후 다음 문서를 작성한다.

| 파일 | 역할 |
|---|---|
| CLAUDE.md | 지속적으로 준수할 핵심 개발 규칙과 완료 조건 |
| README.md | 프로젝트 개요 및 실행 안내 |
| docs/ARCHITECTURE.md | 모듈 구조, 시퀀스, 책임 및 의존성 |
| docs/CONTRACTS.md | HTTP/SSE, Plugin, Catalog, Action 및 상태 규격 |
| docs/USE_CASES.md | 업무별 요구사항 및 검증 조건 |
| docs/RESEARCH.md | 기술 가설 및 선행연구 |
| docs/PLAN.md | 단계별 작업·완료 기준·진행 상태 |
| docs/BENCHMARK.md | 비교 실험 및 평가 기준 |
| docs/DEPLOYMENT.md | 환경 구성 및 이전 절차 |
| docs/references/ | 출처 및 조사 기록 |
| docs/adr/ | 기술적 의사결정 및 변경 근거 |

확정 요구사항, 설계 후보, 연구 가설, 추가 확인 사항을 구분한다. 제시된 설계를 무조건 따르지 말고 대안과 선택 근거를 설명한다. 초기부터 과도한 추상화를 도입하지 않는다. 계획 승인 이후 단계별 구현을 시작하고 매 단계 빌드·테스트·문서 갱신을 수행한다.

응답 및 설계 문서는 한국어로 작성하고 코드 식별자와 기술 용어는 일반적인 영어 명명 규칙을 따른다.
