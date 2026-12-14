# ADR-003: 내부·외부 Transport — REST + SSE

- 상태: 승인 (2026-12-14)

## 배경
A2UI는 transport-agnostic이다. 공식 가이드는 HTTP, SSE, WebSocket, A2A, MCP, AG-UI 바인딩을 언급하고, 공식 샘플은 A2A를 사용한다.

## 결정
- Renderer ↔ Harness: 요청·Action·취소는 REST, 서버→브라우저 메시지는 SSE.
  - 근거: 서버→클라이언트 단방향 스트림이 대부분이다. 재연결(`Last-Event-ID`)이 표준이고 프록시 친화적이다. 양방향 실시간 요구(UC11 등)가 생기면 WebSocket을 재검토한다.
- Harness ↔ Python 서비스: REST(JSON). 초기에는 동기 응답으로 한다. 점진 전달 실험 시 a2ui-service → Harness 구간에 스트리밍 응답(SSE 또는 NDJSON)을 추가로 검토한다.
- A2A는 사용하지 않는다. 내부 서비스 간 통신에는 Agent Card·Task 모델이 불필요한 복잡도다. 외부 에이전트와 상호운용이 필요해지면 재검토한다.

## 결과
- SSE 이벤트 순서·중복·재전송 규칙을 Harness가 책임진다(CONTRACTS §1.2).
- A2UI 메시지는 SSE `a2ui.messages` 이벤트 안에 v1.0 원형 그대로 담는다.
