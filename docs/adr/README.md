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
| [ADR-011](ADR-011-dynamic-layout-and-screen-contract.md) | dynamic 배치 전략, UC01 화면 계약, 영상 목록·썸네일(패키지 ffmpeg) | 승인 |
| [ADR-012](ADR-012-adaptive-video-review.md) | 검색 목적과 후보에 따른 화면 구성 및 단계별 출력 | 제안 |
| [ADR-013](ADR-013-flight-series.md) | 자연어로 비행 기록 조회 및 영상 동기화 | 제안 |
| [ADR-014](ADR-014-video-component-selection.md) | 영상 부품 선택 조건과 그리드·점수 차트 연결 | 제안 |
| [ADR-015](ADR-015-combined-search.md) | 장면 유사도와 비행 기록의 구간 결합 | 제안 |
| [ADR-016](ADR-016-previous-results.md) | 같은 세션의 직전 결과를 이용한 후속 질문 | 제안 |
| [ADR-017](ADR-017-detail-search.md) | 복합 검색 시 짧은 구간 재검증 | 제안 |
| [ADR-018](ADR-018-motion-estimates.md) | 영상 움직임에서 상승·하강 후보 추정 | 제안 |
| [ADR-019](ADR-019-highlights.md) | SentrySearch로 전체 영상에서 드문 장면 검색 | 제안 |
| [ADR-020](ADR-020-quality-search.md) | 품질 실험 영상의 독립 검색과 재생 | 제안 |
| [ADR-021](ADR-021-deployment-bundle.md) | 배포 묶음과 설정 화면 (Linux 실행, vLLM 어댑터, CUDA backend) | 제안 |

새 ADR은 `ADR-NNN-<slug>.md`로 추가한다. 형식: 상태, 배경, 대안, 결정, 결과.
