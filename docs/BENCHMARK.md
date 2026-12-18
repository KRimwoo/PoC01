# BENCHMARK — 비교 실험과 평가 기준

## 1. 원칙
- 같은 데이터·요청·모델·실행 조건에서 Baseline과 Extended를 비교한다.
- 연구 기능은 기능 플래그로 개별 on/off하여 효과를 분리한다(ablation).
- 반복 실행(기본 N=5, 생성 온도 > 0이면 N=10 이상)과 실패 사례를 모두 기록한다.
- Mock 성능과 실제 GPU 성능을 구분하여 별도 표로 보고한다.
- 검색 엔진 성능(Recall@K 등)과 UI 플랫폼 성능을 분리한다.
- 업무 적합성은 자체 Validator 통과가 아니라 독립 요구사항(USE_CASES R-항목)과 Playwright 상호작용 테스트로 판정한다.
- **측정하지 않은 수치는 결과로 제시하지 않는다.** upstream 문서의 수치는 "upstream 보고값"으로만 인용한다.

## 2. 실행 조건 기록 (매 실행, `run-manifest.json`)
값은 설정 파일이 아니라 **각 서비스 `/v1/info`와 응답 diagnostics가 실제로 보고한 값**에서 수집한다. 수집하지 못한 항목은 `null`과 사유로 남긴다(추정 금지).

| 그룹 | 필드 |
|---|---|
| 코드 | git commit, dirty 여부, Harness·서비스·A2UI SDK 버전, catalog 버전 |
| 실행환경 | 프로파일, `AI_EGRESS_POLICY`, OS·아키텍처, CPU·RAM, GPU 종류·수·드라이버·CUDA |
| LLM | provider, serverMode, 엔진 종류·버전, 서버 보고 모델 ID, 모델 리비전/경로 지문, 양자화, 실제 전송한 sampling 파라미터(temperature, top_p, max_tokens, seed), structuredOutput 모드, managed 기동 인자 |
| 임베딩 | provider, SentrySearch commit, backend, 모델 참조·지문, dimensions, quantize, 실제 device, `index-manifest.json` 전체 |
| 데이터 | 영상 manifest 버전, 질의 세트 버전 |
| 실험 | 기능 플래그 상태, 생성 형식, 반복 횟수, 시작·종료 시각 |

Mock provider로 수행한 실행은 결과 표에서 별도로 구분한다.

## 3. 데이터셋
- 질의 세트: UC별 고정 질의(초기 UC01 30개 [후보]), 정상/모호/빈 결과 유도 질의 포함.
- 영상: 공개 라이선스 영상 + 합성 데이터. 실제 시험영상은 Linux 내부에서만 사용하고 결과 요약만 반출(정책 확인 필요).
- 기대 결과: 질의별 Task Contract 요구사항과 상호작용 기대값.

## 4. Baseline 정의
| 요소 | Baseline 값 |
|---|---|
| 생성 형식 | Express (SDK 기본) |
| Catalog | Basic + video catalog 전체 (Pruning 없음) |
| 검증 | SDK `validate_payload`/`RendererState` |
| 수정 | 오류 메시지 재전달 재시도, 최대 2회 [후보] |
| 전달 | Surface 단위 검증 후 전달 |
| 생성 전략 | 결과 Surface는 항상 LLM 생성, Progress는 고정 템플릿 |

### 4.1 결과 화면 생성 방식별 구분 (ADR-010, ADR-011)
| 방식 | 모델이 만드는 것 | 측정 대상 | 결과 표 |
|---|---|---|---|
| `baseline` | A2UI Express 전체 | 생성 성공률(Pass@1), 수정 성공률, 토큰·지연 | 이 문서 §4 Baseline |
| `dynamic` | 블록 3종(player·list·chart)의 행 배치 JSON. 화면은 서버가 조립 | 배치 정확도(모델 배치 vs 사용자 기대 배치), 템플릿 대체율, 지연 | 별도 표. A2UI 생성 성공률과 합치지 않는다 |
| `fallback_only` | 없음 (템플릿) | 비교 기준(하한) | — |

- dynamic 배치 정확도 질의 세트: `benchmark/layout/uc01-layout-requests.v1.yaml`. 프롬프트 예시 문장은 쓰지 않는다. 실행: `scripts/bench-layout.sh <profile> [--repeat N]`
- 첫 결과: `docs/benchmark-reports/2026-12-16-uc01-dynamic-layout.md`

## 5. 지표
| 연구 영역 | 지표 | 측정 방법 |
|---|---|---|
| 공통 | 최초 UI 시간(TTFU), 사용 가능 UI 시간, E2E 지연 P50/P95 | Harness 이벤트 타임스탬프 + Playwright |
| 공통 | LLM 호출 횟수, 입력·출력 토큰 | a2ui-service diagnostics (vLLM usage) |
| 수정 최적화 | 최초 생성 성공률(Pass@1), 수정 성공률, 재시도 수, 회귀 오류, 수정 비용(토큰·시간) | diagnostics |
| 업무 적합성 | 업무 적합률, 위반 검출률(주입된 결함 기준), 상호작용 테스트 통과율 | 결함 주입 세트 + E2E |
| 의미 Catalog | 컴포넌트 선택 정확도, 필수 기능 누락률, 입력 토큰 감소 | 기대 컴포넌트 라벨과 비교 |
| 자동 연계 | 연계 성공률, 잘못된 연결 검출률, 시간 동기화 오차(ms) | UC08 E2E 측정 |
| 하이브리드 | 계층별 처리 비율, 토큰, TTFU, P95 | diagnostics |
| 상태·형상 | 상태 보존율, 복원 정확도, 복원 시간 | Replay 테스트 |
| 자원 | CPU·메모리, 렌더링 시간, 영상 프레임 손실 | 브라우저 Performance API, 시스템 모니터 |
| 연동 방식 | 모델 로딩 시간, subprocess vs Wrapper 검색 지연 | ADR-002 검증용 일회성 측정 |

## 6. 결과 기록
- 원시 결과: `benchmark/results/`(Git 제외), 요약 표와 해석: `docs/benchmark-reports/`(측정 조건 포함).
- 통계: 평균·표준편차·P95, 반복 간 분산. 유의성 검정은 표본이 충분할 때만.
