"""Estimate apparent scale from aerial video only. No telemetry or training input."""
import argparse
import json
import math
from pathlib import Path

import av
import cv2
import numpy as np


def scale_step(a, b):
    pts = cv2.goodFeaturesToTrack(a, 220, 0.01, 9)
    if pts is None or len(pts) < 30:
        return None
    nxt, status, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None)
    keep = status.ravel() == 1
    x, y = pts[keep], nxt[keep]
    if len(x) < 30:
        return None
    matrix, inliers = cv2.estimateAffinePartial2D(x, y, ransacReprojThreshold=2)
    if matrix is None or inliers.sum() < max(25, 0.65 * len(x)):
        return None
    spread = cv2.contourArea(cv2.convexHull(x[inliers.ravel() == 1]))
    if spread < 0.22 * a.size:
        return None
    ratio = math.hypot(matrix[0, 0], matrix[1, 0])
    return math.log(ratio) if 0.85 < ratio < 1.18 else None


def summarize(steps):
    usable = [s for s in steps if s is not None]
    change = sum(usable)
    consensus = sum(s * change > 0 for s in usable)
    direction = 'unknown'
    if len(usable) >= 18 and abs(change) >= 0.03 and consensus >= 14:
        direction = 'up' if change < 0 else 'down'
    return dict(Direction=direction, ScalePct=round(100 * math.expm1(change), 4),
                Valid=len(usable), Agree=consensus)


def analyze(path, ref):
    with av.open(str(path)) as src:
        stream = src.streams.video[0]
        stream.codec_context.thread_count = 2
        prev = None
        target = 0
        steps = []
        origin = None
        for frame in src.decode(stream):
            if frame.time is None:
                continue
            if origin is None:
                origin = frame.time
            t = frame.time - origin
            if t < target:
                continue
            if t > target + 0.15:
                raise ValueError(f'Irregular frame time at {ref} {t}')
            img = frame.reformat(width=480, height=270, format='gray').to_ndarray()
            if prev is not None:
                steps.append(scale_step(prev, img))
                if len(steps) == 20:
                    yield dict(SourceRef=ref, StartSec=target-10, EndSec=target, **summarize(steps))
                    steps = []
            prev = img
            target += 0.5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('videos', nargs='+')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    results = []
    for ref in dict.fromkeys(args.videos):
        path = (args.root / ref).resolve()
        if not path.is_relative_to(args.root.resolve()) or Path(ref).is_absolute():
            raise ValueError(ref)
        rows = list(analyze(path, ref))
        print(ref, len(rows), 'windows', flush=True)
        results.extend(rows)
    if not results:
        raise ValueError('No complete 10-second windows')
    args.output.write_text(json.dumps(results, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    main()
