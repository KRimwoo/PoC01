# 미디어 엔진·브라우저 코덱 확인 기록 (2026-12-14)

ADR-009의 근거. 모두 macOS 15.4.1 arm64에서 직접 확인했다. Linux는 미확인이다.

## 1. 브라우저 `canPlayType` (Playwright Chromium 160.0.8195.19)
| 형식 | 결과 |
|---|---|
| `video/mp4; codecs="avc1.42E01E, mp4a.40.2"` (H.264/AAC) | probably |
| `video/mp4; codecs="av01.0.05M.08"` (AV1) | probably |
| `video/webm; codecs="vp8"` / `"vp9"` / `"av01..."` | probably |
| `video/mp4; codecs="hvc1..."` (HEVC) | "" (불가) |
| `video/ogg; codecs="theora"` | "" |
| `video/quicktime` | "" |
| `video/x-matroska` | maybe |
| `video/mp2t` | "" |

- 단계 2 문서의 "Playwright Chromium은 H.264를 포함하지 않는다"는 확인하지 않은 가정이었고 위 측정으로 틀렸다.
- 재생본을 VP9/Opus WebM으로 정한 이유: 위 결과와 함께 HEVC·MPEG-2·MPEG-4 Part 2 등 원본 코덱 다수가 재생 불가이기 때문이다.

## 2. PyAV `av==19.1.0` (wheel 포함 FFmpeg, libavcodec 63.24.100)
- 디코더 확인: h264, hevc, mpeg2video, mpeg4, vp8, vp9, av1, libdav1d, prores, mjpeg, wmv3, vc1, aac, mp3, mp2, opus, vorbis, pcm, ac3.
- 하드웨어 인코더 `h264_videotoolbox`가 포함되어 있다 → 설정 허용 목록으로 차단한다.
- 코덱 이름: `codec_context.name`은 디코더 이름(AV1이면 `libdav1d`)이다. manifest에는 `codec.canonical_name`(`av1`)을 쓴다.
- 타입 스텁: `av.error.FFmpegError`, `av.rational.AVRational`은 컴파일 모듈이라 `.pyi`만 있다(pyright `reportMissingModuleSource`).

## 3. imageio-ffmpeg `0.8.2` (정적 ffmpeg 9.0, `ffmpeg-macos-aarch64-v9.0`)
- 빌드 옵션에 `--enable-gpl`, libx264, libx265, libvpx, libopus, libsvtav1, libaom 포함. ffprobe 바이너리는 없다(검사는 PyAV로 한다).
- 인코더 확인: libvpx-vp9, libvpx, libopus, libx264, libx265, libsvtav1, mpeg4, mpeg2video, aac, mp2.
- `mp2` 인코더는 44.1 kHz 원본에 192 kb/s를 거부했다("bitrate 192 is not allowed in mp2"). 라이브러리 레시피에 `-ar 48000`을 지정했다.
- heredoc 안에서 ffmpeg를 실행하면 stdin을 읽어 스크립트 나머지를 소모한다 → 항상 `-nostdin`.

## 4. SentrySearch (commit 526c9d0)
- `chunker.SUPPORTED_VIDEO_EXTENSIONS = (".mp4", ".mov")`.
- `_get_ffmpeg_executable()`: PATH의 ffmpeg가 실행되면 그것을, 아니면 `imageio_ffmpeg.get_ffmpeg_exe()`를 쓴다. → 단계 3에서 서비스 기동 시 패키지 ffmpeg를 PATH 앞에 둔다(ADR-009 §7).

## 5. 수집 결과 확인 (공개 라이브러리 7개)
- 원본 MPEG-2 TS의 시작 오프셋 1.423 s → 재생본 시작 0.000 s, 인덱스 사본 0.066 s(H.264 B-frame 지연) 이내. 다른 파생본도 시작 ≤ 0.067 s, 길이 차 ≤ 0.03 s.
- 7개 재생본 모두 Playwright Chromium에서 디코딩·구간 이동 확인(`scripts/e2e.sh mock`, UC01-R3).
