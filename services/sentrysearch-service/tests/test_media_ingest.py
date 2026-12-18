"""수집 통합 테스트: 패키지 ffmpeg로 만든 짧은 합성 영상으로 실제 변환까지 실행한다."""

import json
import subprocess
from pathlib import Path

import av
import pytest
import yaml

from sentrysearch_service.adapters import media_tools
from sentrysearch_service.adapters.media_ingest import IngestSetupError, ingest
from sentrysearch_service.domain.media import FileRef, MediaConfig, MediaManifest
from sentrysearch_service.ingest_media import main, manifest_schema

ROOT = Path(__file__).resolve().parents[3]


def make_video(path: Path, video_args: list[str], audio: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    args = [media_tools.ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y"]
    args += ["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=15:duration=2"]
    if audio:
        args += [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:a",
            "libopus" if path.suffix == ".webm" else "aac",
        ]
    args += [*video_args, "-shortest", str(path)]
    subprocess.run(args, check=True)


@pytest.fixture(scope="module")
def config() -> MediaConfig:
    return MediaConfig.model_validate(
        yaml.safe_load((ROOT / "config/media/default.yaml").read_text(encoding="utf-8"))
    )


@pytest.fixture
def library(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    make_video(src / "cam1/clip.mkv", ["-c:v", "mpeg4"])
    make_video(src / "cam2/clip.webm", ["-c:v", "libvpx", "-deadline", "realtime"])
    (src / "notes.txt").write_text("not a video")
    (src / "broken.mp4").write_bytes(b"not really an mp4")
    return src


def test_ingest_builds_playback_and_index_copies(tmp_path: Path, library: Path, config: MediaConfig) -> None:
    work, manifest_path = tmp_path / "work", tmp_path / "work" / "media-manifest.json"
    report = ingest(library, work, manifest_path, config, log=lambda _: None)

    assert sorted(report.processed) == ["cam1/clip.mkv", "cam2/clip.webm"]
    assert list(report.failed) == ["broken.mp4"]  # 읽을 수 없는 파일은 실패로 보고하고 manifest에서 뺀다

    manifest = MediaManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    items = {i.source_ref: i for i in manifest.items}
    mkv = items["cam1/clip.mkv"]
    assert [(p.role, p.ref) for p in mkv.playback] == [("proxy", "proxy/cam1/clip.mkv.webm")]
    proxy = media_tools.probe(work / mkv.playback[0].ref)
    assert (proxy.container, proxy.video_codec, proxy.audio_codec) == ("webm", "vp9", "opus")
    index = media_tools.probe(work / mkv.index.ref)
    assert (index.container, index.audio_codec) == ("mp4", None)

    webm = items["cam2/clip.webm"]
    assert [(p.root, p.role) for p in webm.playback] == [("source", "original")]
    assert manifest.engine.transcoder.startswith("imageio-ffmpeg ")


def test_second_run_reuses_results(tmp_path: Path, library: Path, config: MediaConfig) -> None:
    work = tmp_path / "work"
    ingest(library, work, work / "m.json", config, log=lambda _: None)
    again = ingest(library, work, work / "m.json", config, log=lambda _: None)
    assert again.processed == []
    assert sorted(again.reused) == ["cam1/clip.mkv", "cam2/clip.webm"]


def test_work_dir_inside_source_is_rejected(library: Path, config: MediaConfig) -> None:
    with pytest.raises(IngestSetupError):
        ingest(library, library / "work", library / "m.json", config, log=lambda _: None)


def test_manifest_schema_matches_committed_contract() -> None:
    committed = json.loads((ROOT / "contracts/media-manifest.schema.json").read_text(encoding="utf-8"))
    assert committed == manifest_schema(), "scripts/export-contracts.sh로 계약을 갱신하라"


def test_library_previews_are_reusable_without_playback_proxy(tmp_path: Path, config: MediaConfig) -> None:
    from sentrysearch_service.adapters.library_previews import preview_name, write_previews
    from sentrysearch_service.domain.config import MediaLocation

    library, work = tmp_path / "library", tmp_path / "work"
    make_video(library / "clip.mp4", ["-c:v", "libx264"], audio=False)
    path = work / "media-manifest.json"
    ingest(library, work, path, config, log=lambda _: None)
    media = MediaLocation.model_validate({"manifest": path, "sourceRoot": library, "workRoot": work})
    item = MediaManifest.model_validate_json(path.read_bytes()).items[0]
    for variant in item.playback:
        if variant.role == "proxy":
            (work / variant.ref).unlink()
    assert write_previews(media) == 1
    output = work / preview_name(item)
    assert output.read_bytes().startswith(b"\xff\xd8")
    assert write_previews(media) == 0
    assert preview_name(item.model_copy(update={"mtime_ns": item.mtime_ns + 1})) != output.name
    output.unlink()
    assert write_previews(media) == 1


def _cli(src: Path, work: Path) -> list[str]:
    return ["--config", str(ROOT / "config/media/default.yaml"), "--source-root", str(src),
            "--work-root", str(work), "--manifest", str(work / "media-manifest.json")]  # fmt: skip


def test_unreadable_file_fails_ingest_unless_partial_is_allowed(tmp_path: Path, library: Path) -> None:
    assert main(_cli(library, tmp_path / "strict")) == 1  # broken.mp4
    work = tmp_path / "partial"
    assert main([*_cli(library, work), "--allow-partial"]) == 0
    manifest = MediaManifest.model_validate_json((work / "media-manifest.json").read_text(encoding="utf-8"))
    assert {i.source_ref for i in manifest.items} == {"cam1/clip.mkv", "cam2/clip.webm"}


def test_partial_still_fails_when_no_video_is_readable(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "broken.mp4").write_bytes(b"not really an mp4")
    assert main([*_cli(src, tmp_path / "work"), "--allow-partial"]) == 1


def test_mpegts_named_mp4_is_ingested(tmp_path: Path, config: MediaConfig) -> None:
    # 녹화 장비가 만든 ".ts.mp4": 확장자는 mp4지만 내용은 MPEG-TS. 헤더에 크기가 늦게 나온다.
    src = tmp_path / "src"
    make_video(src / "rec/cam.ts.mp4", ["-c:v", "libx264", "-bsf:v", "h264_mp4toannexb", "-f", "mpegts"])
    report = ingest(src, tmp_path / "work", tmp_path / "work/media-manifest.json", config, log=print)
    assert report.failed == {}
    (item,) = report.manifest.items
    assert (item.probe.width, item.probe.height) == (320, 240)
    assert item.probe.container == "mpegts"
    assert item.index.root == "work"  # 확장자가 mp4여도 TS 원본을 그대로 인덱싱하지 않는다


def test_recording_cut_mid_stream_is_ingested(tmp_path: Path, config: MediaConfig) -> None:
    # 녹화 중간부터 저장된 TS: 첫 키프레임 전 패킷은 SPS/PPS가 없어 "PPS id out of range" 오류를 낸다.
    whole = tmp_path / "whole.ts"
    args = [media_tools.ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=15:duration=6",
            "-c:v", "libx264", "-g", "30", "-f", "mpegts", str(whole)]  # fmt: skip
    subprocess.run(args, check=True)
    data = whole.read_bytes()
    cut = (len(data) // 3) // 188 * 188  # TS 패킷 경계에서 앞 1/3을 버린다
    src = tmp_path / "src"
    (src / "rec").mkdir(parents=True)
    (src / "rec/cam.ts.mp4").write_bytes(data[cut:])
    report = ingest(src, tmp_path / "work", tmp_path / "work/media-manifest.json", config, log=print)
    assert report.failed == {}
    (item,) = report.manifest.items
    assert (item.probe.width, item.probe.height) == (320, 240)
    assert (tmp_path / "work" / item.index.ref).stat().st_size > 0


def testdecoded_size_reads_frame_dimensions(tmp_path: Path) -> None:
    # 헤더에 크기가 없을 때 쓰는 경로: 앞쪽 프레임을 디코딩해 크기를 얻는다.
    path = tmp_path / "cam.ts.mp4"
    make_video(path, ["-c:v", "libx264", "-f", "mpegts"], audio=False)
    with av.open(str(path)) as container:
        size = media_tools.decoded_size(container, container.streams.video[0], path)
    assert size == (320, 240)


def test_items_from_an_older_plan_are_reprocessed(tmp_path: Path, config: MediaConfig) -> None:
    # 이전 버전은 ".ts.mp4"를 원본 그대로 인덱싱했다. 규칙이 바뀌면 재사용하지 않는다.
    src = tmp_path / "src"
    make_video(src / "rec/cam.ts.mp4", ["-c:v", "libx264", "-f", "mpegts"])
    work = tmp_path / "work"
    manifest_path = work / "media-manifest.json"
    first = ingest(src, work, manifest_path, config, log=print)
    stale = first.manifest.model_copy(
        update={
            "items": [
                first.manifest.items[0].model_copy(
                    update={"index": FileRef(root="source", ref="rec/cam.ts.mp4")}
                )
            ]
        }
    )
    manifest_path.write_text(stale.model_dump_json(by_alias=True), encoding="utf-8")
    second = ingest(src, work, manifest_path, config, log=print)
    assert second.processed == ["rec/cam.ts.mp4"]
    assert second.manifest.items[0].index.root == "work"
