# ADR-004: Baseline 생성 형식 — Express, 비교군 Direct JSON

- 상태: 승인 (2026-12-14)

## 배경
A2UI SDK는 Express(`<a2ui>`, SDK 기본값)와 Direct JSON(`<a2ui-json>`)을 지원하며, 둘 다 스트리밍 파싱이 가능하다. 공식 문서는 Express가 wire JSON보다 약 3배 짧고 스키마 프롬프트 토큰도 적다고 설명한다. 이는 공식 문서의 주장이며 본 프로젝트가 측정한 값이 아니다.

## 결정
- Baseline 결과 Surface 생성은 Express를 쓴다.
- Direct JSON은 비교 실험군으로 둔다. vLLM JSON Schema guided decoding과 결합하기 쉬우므로 Constrained Generation 실험(RESEARCH 7.6)에 사용한다.
- Progress Surface는 LLM 없이 SDK Builder로 서버에서 생성한다.
- 의도 추론은 A2UI 형식이 아닌 일반 JSON Schema structured output으로 한다.

## 결과
- 형식 선택을 `options.format` 파라미터로 노출해 같은 조건에서 비교할 수 있게 한다.
- Express 문법 제약 디코딩 가능성(ANTLR `Express.g4` → vLLM 문법 형식)은 미확인 사항으로 둔다.
