"""Compare explicitly paired, aligned, constant-frame-rate playback videos for offline review."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def compare(reference: Path, candidate: Path) -> dict[str, object]:
    if reference.samefile(candidate):
        raise ValueError("Choose two different recordings")
    videos = [cv2.VideoCapture(str(p)) for p in (reference, candidate)]
    try:
        fps = videos[0].get(cv2.CAP_PROP_FPS)
        if not 0 < fps <= 240 or abs(fps - videos[1].get(cv2.CAP_PROP_FPS)) > 0.001:
            raise ValueError("Paired videos must have identical frame rates")
        frames = []
        while True:
            pair = [v.read() for v in videos]
            if not any(ok for ok, _ in pair):
                break
            if not all(ok for ok, _ in pair):
                raise ValueError("Frame counts differ")
            x, y = (cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) for _, frame in pair)
            if x.shape != y.shape:
                raise ValueError("Frame sizes differ")
            for video in videos:
                if abs(video.get(cv2.CAP_PROP_POS_MSEC) * fps / 1000 - len(frames)) > 0.5:
                    raise ValueError("Expected zero-based constant frame times")
            delta = cv2.resize(cv2.absdiff(x, y), (40, 38), interpolation=cv2.INTER_AREA)
            frames.append(np.flatnonzero(delta > 20).tolist())
        if not frames or any(len(frames) != round(v.get(cv2.CAP_PROP_FRAME_COUNT)) for v in videos):
            raise ValueError("Incomplete decode")
        return {"Fps": fps, "Width": x.shape[1], "Height": x.shape[0],
                "Bytes": candidate.stat().st_size, "Frames": frames}
    finally:
        for video in videos:
            video.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("work_root", type=Path)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    items = {i["sourceRef"]: i["playback"][0] for i in json.loads(args.manifest.read_text())["items"]}

    def video(key: str) -> Path:
        item = items[key]
        root = {"source": args.source_root, "work": args.work_root}[item["root"]].resolve()
        path = (root / item["ref"]).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError("Playback outside media root")
        return path

    record = compare(video(args.reference), video(args.candidate))
    record["Playback"] = items[args.candidate]["ref"]
    record["Reference"] = args.reference
    with args.output.open("x", encoding="utf-8") as output:
        json.dump({args.candidate: record}, output, separators=(",", ":"))
