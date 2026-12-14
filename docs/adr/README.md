# ADR 목록

| 번호 | 제목 | 상태 |
|---|---|---|
| [ADR-001](ADR-001-service-structure.md) | 서비스 구조와 언어: C# Harness + Python 서비스 | 승인 |
| [ADR-002](ADR-002-sentrysearch-integration.md) | SentrySearch 연동: 모듈 직접 사용 FastAPI Wrapper | 승인 (Linux 조사 후 재검토) |
| [ADR-003](ADR-003-internal-transport.md) | Transport: REST + SSE | 승인 |
| [ADR-004](ADR-004-inference-format-baseline.md) | Baseline 생성 형식: Express, 비교군 Direct JSON | 승인 |
| [ADR-005](ADR-005-mock-real-contract.md) | Mock/Real 동일 계약과 오사용 방지 | 승인 |
| [ADR-006](ADR-006-model-engine-configuration.md) | AI 모델·추론 엔진 외부 설정 교체 | 승인 |
| [ADR-007](ADR-007-toolchain-and-quality-gates.md) | 개발 도구 버전과 품질 게이트 | 승인 |
| [ADR-008](ADR-008-uc01-baseline-flow.md) | UC01 Baseline 처리 흐름 세부 결정 (Fallback 위치, matchRef 검사, Progress) | 승인 |
| [ADR-009](ADR-009-media-ingest-packaged-engines.md) | 영상 수집(ingest)과 패키지 포함 미디어 엔진 (다중 포맷, 하드웨어·시스템 도구 비의존) | 승인 |
| [ADR-010](ADR-010-local-ai-real-providers.md) | local-ai 실제 Provider: SentrySearch MLX 인덱싱·검색, Ollama managed | 승인 |

새 ADR은 `ADR-NNN-<slug>.md`로 추가한다. 형식: 상태, 배경, 대안, 결정, 결과.
