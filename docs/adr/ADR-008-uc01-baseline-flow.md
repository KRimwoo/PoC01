# ADR-008: UC01 Baseline 처리 흐름의 세부 결정 (단계 2)

- 상태: 승인 (단계 2 구현으로 확정, 2026-12-14)
- 관련: ADR-004(Express Baseline), ADR-005(Mock/Real 계약), ARCHITECTURE §4·§5, CONTRACTS §1·§2

## 배경
ARCHITECTURE §4는 처리 시퀀스를 설계 수준에서 정했다. 단계 2에서 실제 SDK(`a2ui-agent-sdk` 0.14.1, `@a2ui/web_core` 0.18.0)로 구현하면서 설계와 다르게 정하거나 새로 정해야 할 항목이 생겼다.

## 결정

### 1. Fallback UI는 a2ui-service가 만든다 (설계 변경)
- 설계: 최종 실패 시 Harness가 고정 Fallback Surface로 대체.
- 결정: a2ui-service가 고정 Express 템플릿을 **같은 SDK로 컴파일·검증**해서 돌려주고, `fallbackUsed`와 `fallbackReason`을 함께 보낸다.
- 이유: A2UI 메시지를 만드는 코드가 Harness(C#)와 Python 두 곳에 생기면 SDK 검증을 거치지 않는 경로가 생긴다(CLAUDE.md §4: SDK 기능 재구현 금지). Harness는 A2UI 메시지를 만들지 않고 검사·전달만 한다.
- 대안: Harness가 Fallback JSON 보유 → SDK 버전이 바뀌면 두 곳을 같이 고쳐야 해서 기각.

### 2. 미발급 matchRef가 있으면 `fallback_only`로 다시 요청한다 (UC01-R4)
- Harness는 compose 결과에서 `matchRef` 키의 값과 `mr_` 형식 문자열을 모두 찾아, 이번 Generation에서 발급한 집합과 비교한다.
- 하나라도 미발급이면 그 UI는 버리고 `strategy: fallback_only`로 다시 요청한다. 그 결과에도 미발급 참조가 있으면 `UI_REFERENCE_INVALID`로 실패한다.
- 버린 참조는 diagnostics의 `rejectedReferences`에 기록한다. 다른 참조로 바꿔 끼우지 않는다(CLAUDE.md §5).

### 3. a2ui-service는 무상태: 갱신은 priorMessages로 상태를 다시 만든다
- SDK의 update 컴파일은 기존 Surface 상태가 없으면 실패한다("Surface not found"). 요청마다 `priorMessages`를 `RendererState`에 commit한 뒤 컴파일한다.
- Harness는 Surface별 메시지 스냅샷(`surface_snapshots`)을 쌓아서 보낸다.

### 4. Progress Surface는 `updateDataModel`로 갱신하고 삭제하지 않는다
- 설계 후보였던 "결과 완료 시 Progress 삭제"는 채택하지 않았다. 완료·실패 단계가 화면에 남아야 사용자가 마지막 상태를 확인할 수 있다.
- Renderer는 현재 Generation의 Surface만 표시하므로 이전 Progress는 화면에 쌓이지 않는다.

### 5. 결과 표시 정책
- `title`은 `결과 {rank}`. 파일명은 경로의 일부라서 브라우저에 보내지 않는다(CLAUDE.md §2.3).
- `score`는 검색 응답 값을 그대로 쓴다. 정규화·반올림은 Renderer 표시 단계(소수 둘째 자리)에서만 한다.
- matchRef 형식: `mr_` + 128비트 난수의 hex 32자. 추측할 수 없고, 형식이 다르면 Renderer가 URL을 만들지 않는다.

### 6. 결과 선택은 data binding, 재검색은 Action
- 선택·재생은 `selection` 양방향 바인딩으로 Renderer 안에서 처리한다. 서버 왕복이 없다.
- 재검색은 `video.search.refine` Action으로 Harness에 보내고, Harness가 허용 목록·context 스키마·Surface 소유 세션을 검증한 뒤 새 Generation을 시작한다.

### 7. 세션당 활성 Generation 1개
- 같은 세션에서 새 Generation이 시작되면 진행 중인 Generation을 취소한다(`generation.cancelled`).

### 8. 외부 API backend의 egress 판정
- gemini, qwen-cloud backend의 실제 접속 호스트는 SDK 내부 값이거나 환경변수로 바뀔 수 있어 설정만으로 확정할 수 없다. 그래서 이 두 backend는 `AI_EGRESS_POLICY=public`에서만 허용한다. litellm은 `apiBase` 호스트로 판정한다(ADR-006 보완).

### 9. 실행 프로파일은 셸 env 파일로 정의한다
- `config/profiles/<profile>.env`를 `scripts/run-profile.sh`와 `scripts/e2e.sh`가 읽어 4개 프로세스를 띄운다. 비밀값이 없는 `mock.env`만 Git에 등록하고, 나머지는 `.env.example` 템플릿만 둔다.

## 결과
- Harness 테스트(55)와 Playwright E2E(UC01-R1~R4, R8)가 위 결정을 검증한다.
- Extended(Repair)는 결정 1의 Fallback 이전 단계에 들어간다. Fallback 위치는 바뀌지 않는다.
