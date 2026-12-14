# ADR-001: 서비스 구조와 언어 — C# Harness + Python 서비스

- 상태: 승인 (2026-12-14)
- 관련: ADR-002, ADR-003

## 배경
- 브리프는 C# ASP.NET Core Harness를 제시했다.
- A2UI 공식 Agent SDK는 Python, TypeScript, Dart만 있고 C# 구현은 없다(commit `a0281b0`).
- A2UI SDK는 HTTP 서버를 포함하지 않는다(프레임워크 비의존 원칙).
- SentrySearch는 Python 3.11–3.12 라이브러리/CLI이며 HTTP API가 없다.

## 검토한 대안
| 대안 | 장점 | 단점 |
|---|---|---|
| A. Python 단일 백엔드 | 프로세스·계약 최소, 실험 패키지와 eval 직접 사용 | 브리프의 C# 방향과 다름, 정적 타입 보장 약함 |
| B. **C# Harness + Python 서비스(a2ui, sentrysearch)** | 브리프 방향 유지, Harness의 강한 타입·NetArchTest, 서비스 경계 명확, GPU 의존성 격리 | 언어 2개, 서비스 간 계약·프로세스 증가 |
| C. TypeScript 단일 | 프론트와 언어 통일 | 실험 패키지(cascade 등) 미지원, SentrySearch는 결국 Python 서비스 필요 |

## 결정
대안 B. 사용자가 C# Harness 구조를 유지하도록 지시했다.
- Harness: ASP.NET Core (.NET 10 LTS).
- a2ui-service: Python FastAPI + `a2ui-agent-sdk`. Harness 내부 통신용이므로 A2A가 아닌 REST(ADR-003).
- sentrysearch-service: Python FastAPI Wrapper(ADR-002).

## 결과
- 계약 단일 원천(`contracts/` OpenAPI)과 양쪽 계약 테스트가 필수가 된다.
- 프로세스 4개(+vLLM). 로컬 실행은 스크립트로 일괄 기동한다.
- a2ui-service는 무상태로 두고 상태는 Harness가 보유해서 Event Sourcing 원천을 하나로 유지한다.
