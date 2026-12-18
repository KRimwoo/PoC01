# ADR-011: dynamic 배치 전략, UC01 화면 계약, 영상 목록·썸네일

- 상태: 승인 (2026-12-16). 구현: Codex 작업분(2026-12-15). 검토 후 수정·문서화: Claude
- 관련: ADR-008(UC01 Baseline 흐름), ADR-009(수집·패키지 엔진), ADR-010(local-ai, §5.1 baseline 측정), RESEARCH §7.3(Task Contract), `docs/benchmark-reports/2026-12-16-uc01-dynamic-layout.md`

## 배경
- ADR-010 §5.1: M1 + qwen3:4b는 결과 화면 전체(Express)를 생성하지 못했다. 1회 476 s가 걸렸고 검증에도 실패했다. 그래서 local-ai는 `fallback_only`(템플릿)였다.
- 이 상태로는 local-ai에서 사용자 요청이 화면에 반영되지 않는다. 연구 우선순위 1번(Task Contract)도 실제 화면으로 시험할 수 없었다.

## 결정
### 1. `dynamic` 결과 화면 전략 (`VideoWorkflow:ComposeStrategy=dynamic`)
- 모델은 **블록 배치만** 고른다.
  - 출력: `{"rows": [[block, ...], ...]}`. 행은 1–3개, 각 행에 블록 1–2개. 블록은 `player`, `list`, `chart`다.
  - JSON Schema 구조화 출력으로 받는다(`ollama_format`).
- 서버(a2ui-service `tasks/layout.py`)가 배치를 검증한다. `player`와 `list`는 각 1개 필수, 중복은 금지다.
- 검증을 통과하면 서버가 검색 결과·선택·재검색 연결을 넣어 Express를 조립하고, SDK로 컴파일·검증한다.
- 실패하면 최대 `maxAttempts`까지 재시도하고, 그래도 실패하면 템플릿으로 대체한다(ADR-008과 같은 방식).
- 결과가 0건이면 LLM을 호출하지 않고 템플릿을 쓴다.
- 모델 입력은 원래 요청 문장이다(`options.requestText`). 검색어는 의도 추론이 배치 지시를 뺀 문장이다.
  - 의도 추론 프롬프트에 "배치·차트·플레이어 크기·위치 지시는 검색어에서 뺀다"를 추가했다.
  - 2026-12-16 측정에서 3건 모두 검색어만 남았다.

연구상 구분 (중요)
- `dynamic`은 A2UI 생성이 아니다. **정해진 블록 3종의 격자 배치 선택(slot filling)**이다.
- 측정 결과는 baseline(모델이 Express 전체를 생성)과 별도 표로 보고하고, A2UI 생성 성공률로 해석하지 않는다(BENCHMARK §4.1).
- 첫 측정(2026-12-16): 프롬프트에 없는 요청 35개 중 20개(57%)가 기대 배치와 일치했다. 지연은 P50 1.7 s. 주된 오류는 가로 배치를 세로로 쌓는 경향이다. 자세한 내용은 벤치마크 보고서에 있다.
- 동적 화면 생성 방식의 고도화는 별도로 진행한다. 이 ADR은 현재 구현을 기록한다.

### 2. UC01 화면 계약 (`VideoWorkflow:EnableTaskContract`, Harness `VideoTaskContract`)
SDK 검증을 통과한 결과 화면(단일 `createSurface`)을 Harness가 발급한 결과와 대조한다. 검사 항목:

| 항목 | 내용 |
|---|---|
| `surface` | 모든 컴포넌트가 root에서 한 번씩 도달 가능 |
| `results` | 목록이 `/results`에 바인딩되고, `/results`가 발급 결과와 정확히 일치 |
| `playback` | 목록 선택과 플레이어가 같은 `/selection`에 바인딩되고, 첫 결과로 초기화 |
| `refine` | TextField와 `video.search.refine` 버튼이 `/refine/query`에 연결 |
| `chart` | 차트는 최대 1개, 목록과 같은 경로에 바인딩 |
| `empty` | 0건이면 목록·플레이어가 없고, 버튼 라벨이 아닌 안내 Text가 있음 |
| `references` | 미발급 matchRef 참조 |

처리 규칙
- 위반이 있으면 템플릿으로 다시 만들고, 템플릿도 다시 검사한다.
- 템플릿도 위반하면 결과를 보내지 않고 `UI_CONTRACT_INVALID`(또는 `UI_REFERENCE_INVALID`)로 실패시킨다.
- 결과는 완료 이벤트의 `summary.taskContract {dynamic, rejected[]}`로 알린다.
- 안내 문구의 **내용(언어·표현)은 검사하지 않는다**. 처음 구현은 한국어 템플릿 문구에 의존했는데, 2026-12-16에 구조 검사로 바꿨다.
- 플래그는 기본값이 없는 필수 설정이다(`appsettings.json`에서 `true`). 꺼도 미발급 참조 검사는 유지한다.
- 한계: 고정 경로(`/results`, `/selection`, `/refine/query`)를 전제로 하므로, 현재 템플릿·dynamic 조립 화면에 맞춘 계약이다. 의미 catalog(RESEARCH §7.1)와 연계한 일반화는 후속 과제다.

### 3. `VideoScoreChart` (video catalog)
- 속성은 `{items, selection}`이고, 목록과 같은 `/results`·`/selection`에 바인딩한다.
- 막대를 선택하면 목록·플레이어의 선택이 함께 바뀐다(양방향 바인딩, action 없음).

### 4. 영상 목록(`/api/library`)과 썸네일
- `GET /api/library`
  - 응답: `[{id, title, durationSec}]`.
  - `id`는 sourceRef SHA-256의 앞 16자리다. manifest 순서와 무관하고 경로를 드러내지 않는다. 처음 구현은 manifest 순번이었다.
- `GET /api/library/{id}/preview`(길이의 25% 지점), `GET /api/media/{matchRef}/thumbnail`(구간 중간 지점): 둘 다 JPEG를 돌려준다.
- 표시 제목은 **데이터셋 메타데이터**로 다룬다.
  - 프로파일의 `Media:TitlesFile`(JSON `{sourceRef: 제목}`, 선택)에서 읽는다. 공개 라이브러리는 `datasets/public/titles.json`이다.
  - 파일이 없거나 제목이 없는 영상은 "영상 NN"으로 표시한다.
  - 처음 구현은 제목을 Harness 기본 설정(`appsettings.json`)에 넣었다. 사내 전환 때 코드 변경이 필요해지므로 옮겼다.
- 2026-12-18 변경. 목록용 JPEG는 인덱싱 시 원본에서 패키지 ffmpeg로 미리 만든다. mock은 수집 시 만든다. workRoot의 `preview-v1-<hash>.jpg`에 저장한다. hash는 sourceRef, sizeBytes, mtimeNs를 LF로 연결한 UTF-8 값의 SHA-256 소문자 16진수다. 파일이 없으면 404를 반환한다. 기존 영상은 `--previews-only`로 보충한다.
- 검색 결과 구간의 썸네일 추출은 Harness가 **패키지 ffmpeg**(imageio-ffmpeg 실행 파일)를 직접 실행한다(ADR-009 보완).
  - `Media:FfmpegPath`는 필수이고, 기동 시 절대 경로·존재 여부를 검사한다. 시스템 PATH의 ffmpeg로 대체하지 않는다. 처음 구현은 `?? "ffmpeg"`로 대체했다.
  - 실행 스크립트(`scripts/lib/stack.sh`)가 미디어 엔진 환경(sentrysearch-service venv, ADR-009)에서 경로를 조회한다. 미디어 엔진이 그 환경에만 설치되어 있기 때문이다.
  - 실행 제약: 입력은 matchRef·manifest로 해석한 파일뿐이다(`-protocol_whitelist file`). 동시 실행 2개, 10 s 시간 제한, 출력 400×224 이하 JPEG 1장.
- 대안 (보류): sentrysearch-service에 프레임 추출 API를 두고 Harness가 중계하는 방식이 ADR-009의 "미디어 엔진은 미디어 서비스에" 원칙에 더 맞다. 하지만 mock 프로파일의 검색 서비스는 수집 manifest를 모르므로 계약·mock 확장이 필요하다. 썸네일 수요가 커지면 다시 검토한다.

### 5. 화면 (frontend)
- 배치 예시 버튼은 `/api/info`의 `composeStrategy`가 `dynamic`일 때만 보인다. 프로파일 이름으로 기능을 정하지 않는다.
- 선택한 예시는 사용자 검색어 뒤에 `, `로 덧붙여 보낸다. 기본 검색어를 넣거나 별도 구분자를 쓰지 않는다.
- 진행 단계별 소요 시간은 서버 이벤트의 `elapsedMs`로 표시한다. 화면 검증 결과는 접을 수 있는 영역에 둔다.

## 결과
- local-ai는 `dynamic`(배치 선택 + 서버 조립)이다. mock·gpu는 `baseline`을 유지한다.
- [확인 필요] dynamic 배치 정확도 개선(별도 진행). 같은 질의 세트(`benchmark/layout/uc01-layout-requests.v1.yaml`)로 다시 측정해 비교한다.
- [확인 필요] 화면 계약의 위반 검출률: 주입 결함 세트를 넓히고, 실제 모델 출력에서 나오는 위반 분포를 함께 본다.
