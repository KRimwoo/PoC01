# ADR-002: SentrySearch 연동 — Python 모듈 직접 사용 FastAPI Wrapper

- 상태: 승인 (2026-12-14). 사내 Linux에 SentrySearch HTTP 래퍼가 없음을 사용자가 확인함 → Wrapper 배포 확정
- 근거 소스: SentrySearch commit `526c9d0`

## 배경
- SentrySearch는 HTTP API가 없고, `search` CLI는 JSON 출력 옵션이 없다.
- `embedder.get_embedder()`는 프로세스 전역 싱글톤이다. CLI `shell` 명령 문서에 따르면 local backend는 `search` 호출마다 모델을 다시 로딩한다.
- CLI는 `~/.sentrysearch/last_search.json` 등 전역 파일을 쓰고, 기본값으로 클립을 트리밍한다.

## 대안 비교
| 기준 | CLI subprocess | 모듈 직접 사용 Wrapper |
|---|---|---|
| 모델 로딩 | 호출마다 반복 | 기동 시 1회 |
| 결과 형식 | stdout 파싱 또는 전역 캐시 파일 | 구조화된 dict |
| 동시성 | 전역 파일 경쟁 | 직렬화 큐로 제어 |
| 부수효과 | 클립·캐시 파일 생성 | 필요한 함수만 |
| 오류 처리 | exit code, stderr | 예외 타입 |
| upstream 결합 | 공개 CLI (낮음) | 내부 모듈 (높음) |

## 결정
모듈 직접 사용 FastAPI Wrapper(`services/sentrysearch-service`).
- 사용 API는 `search_footage`, `search_footage_by_image`, `rank_highlights`, `trim_clip`, `SentryStore`, `detect_index`/`get_all_stats`, `get_embedder`로 한정한다. `_`로 시작하는 함수는 쓰지 않는다.
- SentrySearch commit을 고정하고, upstream API 계약 테스트(시그니처·반환 키)를 둔다.
- SentrySearch import는 어댑터 모듈 한 곳에서만 한다(import-linter).
- 기동 시 `get_embedder(backend, ...)`를 명시적으로 초기화한다. 하지 않으면 기본값 gemini(외부 API)가 생성되기 때문이다. 외부 backend는 기본적으로 거부한다.
- uvicorn worker 1개, 추론은 직렬화한다.

## 기존 Linux HTTP API에 대한 결정 규칙
단계 4의 읽기 전용 조사 결과에 따라 다음과 같이 처리한다.
- 기존 API가 텍스트·이미지 검색과 구간 정보를 구조화된 응답으로 제공하면: Harness에 `ExistingApiSentrySearchClient`를 추가하고, Wrapper는 그 환경에 배포하지 않는다. 계약 차이는 Harness 어댑터에서 정규화한다.
- 기능이 부족하거나 API가 없으면: Wrapper를 배포한다. 기존 서비스는 변경하지 않는다.

## 결과
- 성능: 모델 상주로 검색 지연에서 모델 로딩 시간이 빠진다. 효과 크기는 단계 5에서 실측한다.
- 유지보수: upstream 내부 API가 바뀌면 깨질 수 있다. commit 고정과 계약 테스트로 조기에 검출한다.
- subprocess 방식은 장애 진단용 비상 경로로만 문서화한다.
