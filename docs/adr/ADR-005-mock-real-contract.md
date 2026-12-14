# ADR-005: Mock과 Real의 동일 계약 및 오사용 방지

- 상태: 승인 (2026-12-14)

## 배경
브리프 요구사항:
- Mock은 정상, 빈 결과, 지연, 오류, 잘못된 생성 결과를 재현해야 한다.
- 실제 환경에서 Mock으로 묵시적 대체가 일어나면 안 된다.

## 결정
- Mock은 같은 Python 서비스의 provider 모드로 구현한다.
  - sentrysearch-service: `SS_PROVIDER=mock`
  - a2ui-service: `LLM_PROVIDER=mock`
- Harness는 Mock이든 Real이든 같은 HTTP 클라이언트 코드를 탄다.
- 시나리오는 `X-Mock-Scenario` 헤더나 설정으로 선택한다. Real provider에서 이 헤더가 오면 400을 반환한다.
- 같은 계약 테스트 스위트를 mock과 real 서비스 양쪽에 실행한다.
- 각 서비스의 `/v1/info`는 provider를 노출한다.
  - Harness는 `PROFILE=gpu`에서 mock이 감지되면 기동을 실패시킨다.
  - 실행 중에도 각 응답의 provider 식별자를 기록한다.
- C# 단위 테스트에서만 in-process fake를 허용한다. 테스트 프로젝트 밖에서 fake를 참조하면 NetArchTest가 실패한다.

## 결과
- Mock 전용 코드 경로가 프로덕션 Harness에 존재하지 않는다.
- 벤치마크 기록에 provider가 남으므로 Mock 성능과 실제 성능이 섞이지 않는다.
