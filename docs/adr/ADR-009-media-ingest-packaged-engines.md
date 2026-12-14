# ADR-009: 영상 수집(ingest)과 패키지 포함 미디어 엔진

- 상태: 승인 (사용자 요구 2026-12-14, 단계 3 선행 작업으로 구현)
- 관련: ARCHITECTURE §9, CONTRACTS §1.1·§7, DEPLOYMENT §7, ADR-002, ADR-006

## 배경
사용자 요구 [확정 요구사항]:
1. 여러 영상 포맷(컨테이너·코덱)을 지원한다. 특정 코덱(H.264) 하나만 되게 하는 것이 아니다.
2. 실행 컴퓨터에 특정 브라우저(Google Chrome)가 있다고 가정하지 않는다.
3. 하드웨어 인코더·디코더에 의존하지 않는다. 영상 처리 도구는 소프트웨어에 패키지로 포함한다(시스템 ffmpeg 등에 의존하지 않음).

확인한 사실 (`docs/references/media-engines-2026-12-14.md`):
- 브라우저가 재생할 수 있는 형식은 브라우저마다 다르다. Playwright Chromium 160(macOS)에서 HEVC·MPEG-2 TS·QuickTime·Theora는 재생할 수 없다.
- SentrySearch(526c9d0)는 `.mp4`, `.mov`만 인덱싱하고, ffmpeg는 PATH의 것을 먼저 쓴다.

## 결정
1. **원본은 읽기 전용, 수집 단계에서 파생본을 만든다.** sentrysearch-service에 수집 도구(`python -m sentrysearch_service.ingest_media`, `scripts/ingest-media.sh <profile>`)를 둔다.
   - 원본 루트(`VIDEO_ROOT`)를 훑어 ffmpeg가 읽을 수 있는 모든 영상(설정 `sourceExtensions`)을 PyAV로 검사한다.
   - **재생본**: 브라우저 내장 소프트웨어 디코더로 재생되는 VP9/Opus WebM을 만든다. 원본이 설정 `directPlay` 규칙(WebM + VP8/VP9 + Opus/Vorbis/무음)에 맞고 시간축이 0초에서 시작하면 원본을 그대로 쓴다.
   - **인덱스용 사본**: SentrySearch가 읽을 수 있게 `.mp4`/`.mov`가 아니거나 시간축이 어긋난 원본은 MP4로 remux(H.264/HEVC) 또는 libx264로 변환한다(영상만).
   - 모든 파생본은 시작 시각을 0초로 맞춘다(`-avoid_negative_ts make_zero`). 그래서 검색 결과의 초 단위 구간이 원본·재생본·인덱스 사본에서 같은 장면을 가리킨다.
   - 결과는 `media-manifest.json`(계약 `contracts/media-manifest.schema.json`)에 원자적으로 기록한다. 같은 설정 지문(`configSha256`)·원본 크기·수정 시각이면 다시 만들지 않는다.
2. **미디어 엔진은 Python 패키지로 고정한다.** 검사는 PyAV(`av==19.1.0`, FFmpeg 라이브러리 포함 wheel), 변환은 imageio-ffmpeg(`imageio-ffmpeg==0.8.2`, 정적 ffmpeg 9.0 바이너리 포함)를 쓴다. 시스템 ffmpeg를 찾지 않는다.
3. **하드웨어 가속을 쓰지 않는다.** 모든 ffmpeg 호출에 `-hwaccel none`, PyAV는 `hwaccel=None`. 설정의 인코더 이름은 소프트웨어 인코더 허용 목록(`libvpx-vp9`, `libvpx`, `libx264`, `libx265`, `libsvtav1`, `mpeg4`, `mpeg2video` / `libopus`, `aac`, `mp2`)으로 검증하고, 그 밖(예: `h264_videotoolbox`, `*_nvenc`, `*_vaapi`, `*_qsv`)은 설정 오류로 기동을 거부한다.
4. **Harness는 manifest로만 재생 후보를 안다.** 기동 시 manifest를 검증하고(형식, 경로 안전성, 파일 존재, 루트 밖 링크) 실패하면 기동을 중단한다. 검색 결과의 영상이 manifest에 없으면 다른 영상으로 바꾸지 않고 `MEDIA_NOT_PREPARED`로 실패한다.
5. **브라우저가 후보를 고른다.** `GET /api/media/{matchRef}/sources`가 후보 목록(URL, codecs 포함 MIME)을 주고, `<video>`의 `<source type>` 선택 규칙으로 재생 가능한 첫 후보를 쓴다. 후보 URL은 순서 번호(`/api/media/{matchRef}/{index}`)라 파일 경로·형식이 노출되지 않는다.
6. **E2E는 Playwright가 버전을 고정해 내려받는 Chromium으로 실행한다.** Linux에서는 `playwright install --with-deps chromium`.
7. [단계 3 예정] SentrySearch 실제 provider는 인덱스용 사본을 인덱싱하고, 서비스 기동 시 패키지 ffmpeg를 PATH 앞에 둔다. 검색 결과의 경로는 manifest로 원본 `sourceRef`로 되돌린다.

## 대안
- 시스템 Chrome으로 H.264 재생 (기각): Chrome 설치를 보장할 수 없고 H.264 외 포맷은 여전히 재생되지 않는다.
- 요청 시 실시간 변환 스트리밍 (기각): 구간 이동(seek)·Range 처리와 CPU 사용을 예측하기 어렵다. 검색 대상은 미리 인덱싱하므로 수집 시점 변환이 자연스럽다.
- 시스템/Homebrew ffmpeg (기각): 설치 여부·버전·빌드 옵션이 컴퓨터마다 다르다.
- 재생본 H.264 MP4 (기각): Chromium 계열 일부 빌드와 다른 브라우저에서 보장되지 않는다. VP9/Opus는 주요 브라우저의 내장 소프트웨어 디코더로 재생된다.

## 결과
- 원본과 같은 크기 수준의 저장 공간이 추가로 든다. 공개 테스트 라이브러리(7개, 합계 약 25분 29초) 기준 재생본 304 MB, 인덱스 사본 98 MB (2026-12-14 측정, macOS arm64).
- 수집 시간: 같은 라이브러리 전체 신규 처리 2분 30초(벽시계), 재실행(전부 재사용) 수 초 (2026-12-14, macOS arm64·RAM 16 GB에서 1회 측정).
- 재생본 설정(`config/media/default.yaml`)을 바꾸면 `configSha256`이 바뀌어 전체를 다시 만든다.
- [확인 필요] 두 패키지에 포함된 FFmpeg는 GPL 빌드(libx264, libx265 포함)다. 사내 배포 정책에 맞는지 확인해야 한다. 맞지 않으면 LGPL 빌드 + 허용 인코더만으로 바꾸는 방안을 검토한다(설정·허용 목록 변경, 코드 구조는 유지).
- [확인 필요] Linux Chromium의 VP9/Opus 재생은 단계 4에서 실측한다.
