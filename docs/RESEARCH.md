# RESEARCH — 연구 가설과 선행연구

아래 항목은 확정 명세가 아니라 **검증할 가설**이다. 각 가설은 A2UI 공식 SDK(commit `a0281b0`)의 지원 범위와 비교해 자체 기여 여지를 판단했다. 근거: [references/source-analysis-2026-12-14.md](references/source-analysis-2026-12-14.md).

## 1. 우선순위 (SDK 중복 반영)
| 순위 | 가설 | SDK 현황 | 자체 기여 여지 |
|---|---|---|---|
| 1 | 7.3 Task Contract 업무 적합성 검증 | eval Stage2 결정적 assertion(오프라인)만 있음 | 런타임 검증, 업무별 Contract 언어, 독립 평가 기준 |
| 2 | 7.6 생성·검증·수정 루프 최적화 | 런타임 Repair 없음, eval에 오류 메시지 재전달 재시도만 | 구조화 오류 피드백, 규칙 수정·부분 재생성 선택 |
| 3 | 7.1 의미 Catalog + 7.4 자동 연계 | Pruning 메커니즘, 스키마 그래프 있음. 배선은 `@path` 양방향 바인딩으로 이미 가능 | 업무 의미 메타데이터, 단위·시간 기준 호환성 검증, 바인딩 path 자동 배정 |
| 4 | 7.7 상태·형상 관리 | `RendererState`(Agent 측 미러)만 | Event Sourcing, Snapshot/Replay, State Reconciliation |
| 5 | 7.5 하이브리드 생성 | 실험적 `DecisionCascadeRouter`(TEXT_ONLY/TEMPLATE/PRUNED_CATALOG/FULL_CATALOG/SANDBOX_APP) | 재구현하지 않음. Cascade를 비교 기준으로 하고 업무 중요도·응답시간 기준 정책만 검토 |
| 6 | 7.2 AI Component Factory | Dart `a2ui_cli`가 catalog 검증·타입 코드 생성 | 개발 단계 보조 도구. 마지막 순위 |

## 2. 가설별 연구 설계

### 7.3 Task Contract
- **가설**: 스키마·토폴로지 검증을 통과한 UI 중 일부는 업무 요구를 충족하지 못하며, 업무 Contract 검증이 이를 검출하고 Repair와 결합 시 업무 적합률을 높인다.
- **Contract 초안 형식**: `required_capabilities`(예: VideoPlayback), `required_bindings`(예: 결과 matchRef ↔ VideoPlayer source), `evidence_rules`(참조는 발급 목록 내), `behavioral_checks`(선택 시 재생 위치).
- **검증 계층 구분**: Syntax/Schema/Structural(SDK) vs Semantic/Task(Contract, 정적) vs Behavioral(Playwright 상호작용, 독립 평가).
- **독립성**: Contract Validator와 평가 기준(USE_CASES의 R-항목 + E2E)은 별도 작성. 평가는 Validator 결과를 사용하지 않는다.

### 7.6 Repair
- **Baseline**: 오류 메시지를 그대로 모델에 재전달(최대 k회) — SDK eval 방식과 동일.
- **Extended 구성요소**: Structured Error Feedback(위치·유형·허용 값·영향 범위), 결정적 규칙 수정(의미 보존이 증명되는 경우만), 부분 재생성(해당 Surface 하위 트리), 전체 재생성, Fallback/Reject.
- **제약**: 존재하지 않는 근거 참조를 다른 참조로 대체하는 수정 금지. 수정 후 전체 재검증.
- **Constrained Generation**: Direct JSON은 vLLM JSON Schema guided decoding 적용 가능. Express는 ANTLR 문법(`Express.g4`)을 vLLM 문법 제약 형식으로 변환해야 함 — 가능성 [확인 필요].

### 7.1 + 7.4 의미 Catalog / 자동 연계
- 메타데이터: capability, 데이터 의미(semanticType), 단위, 시간 기준(timeBase: media/utc/mission), 입력·출력 이벤트, 적용 업무, 자원 비용.
- 표준 catalog는 수정하지 않고 `catalog.semantic.json`으로 분리(확장 키 허용 여부 미확인).
- 활용: 업무별 후보 선정 → SDK `ComponentPruningTransformer`에 allow-list 전달(메커니즘 재사용).
- 자동 연계: 출력(VideoPlayer.currentTime, unit=s, timeBase=media) → 공유 data path → 입력(TelemetryChart.cursor, timeBase=utc)일 때 오프셋 변환 필요성 검출. 배선 자체는 A2UI 데이터 바인딩 사용.
- 온톨로지는 JSON 규칙으로 한계가 확인될 때만 검토.

### 7.7 상태·형상 관리
- Harness `events` 테이블을 Event Sourcing 원천으로 사용. Surface revision, catalog/renderer 버전, matchRef, 검증 결과 기록.
- Semantic Diff: 화면 재구성 시 동일 matchRef의 VideoPlayer 재생 위치, 선택 상태, 차트 확대 범위, 입력값 보존(State Reconciliation).
- 지표: 상태 보존율, Replay 복원 정확도·시간.

### 7.5 하이브리드 생성
- 화면 구조: 고정 Shell(검색 입력, 상태 표시, 오류 영역) + 동적 Surface.
- 생성 전략: Template/Cache, Rule, Decision Model, Generative 중 선택. SDK Cascade를 1차 구현으로 사용.
- 모델 교체(vLLM 모델)와 생성 표현 교체(Express/Direct JSON)를 별도 변수로 실험.

### 7.2 Component Factory
- 요구사항·ICD → 컴포넌트 코드·catalog·semantic 메타데이터·테스트 초안 생성. 빌드·정적 분석·테스트·개발자 승인 후 등록. 운용 중 생성 코드 실행 금지.

## 3. 선행연구 조사 계획
기록 형식(조사 완료 시 `docs/references/literature/`에 항목별 파일): 제목, 저자, 연도, URL/DOI, 실제 기여, 한계, 본 연구와의 관계, **원문 확인 여부**.

아래 목록은 조사 착수용 후보이며 **모두 원문 미확인** 상태다. 서지 정보는 원문 확인 시 검증한다.

| 분야 | 후보 (원문 미확인) | 관련 가설 |
|---|---|---|
| Model-Based UI / CAMELEON | Calvary et al., "A Unifying Reference Framework for Multi-Target User Interfaces" (Interacting with Computers, 2003) | 7.1, 7.5 |
| Task Model | Paternò, ConcurTaskTrees 관련 연구 (1997년 전후) | 7.3 |
| Adaptive UI / 최적화 생성 | Gajos & Weld, SUPPLE (IUI 2004) | 7.5 |
| Constraint-Based UI Generation | 조사 필요 | 7.1, 7.4 |
| Semantic Component Composition | 웹 서비스 의미 조합 연구 조사 필요 | 7.4 |
| Generative UI | LLM 기반 UI 생성 연구 조사 필요(2023~) | 전체 |
| Constrained Decoding | Willard & Louf, "Efficient Guided Generation for LLMs" (2023, Outlines); XGrammar (2024) | 7.6 |
| Incremental Rendering | 조사 필요 | 6장 스트리밍 |
| Event Sourcing | Fowler, "Event Sourcing" (2005, 웹 아티클) | 7.7 |
| State Reconciliation | React reconciliation 문서, CRDT 관련 연구 조사 필요 | 7.7 |
| Task-Based Usability Evaluation | 조사 필요 | 평가 방법 |
| 공식 자료 | A2UI eval 설계(`eval/DESIGN.md`), A2UI decision model 가이드 | 7.5, 평가 |

신규성 주장 원칙: 선행연구와 A2UI 공식 기능 대비 차이가 원문으로 확인된 범위에서만 주장한다.
