"""Run the SentrySearch reranking experiment against a local Ollama vision model."""

import argparse
import base64
import io
import json
import math
import os
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import av
from sentrysearch.reranker import (
    RERANK_SCHEMA,
    build_rerank_prompt,
    parse_rerank_response,
    rerank_results,
)


class LocalVision:
    def __init__(self, args, candidates):
        self.args = args
        self.candidates = candidates
        self.errors = []
        self.http = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()
        )

    def score(self, query, clip_path, verbose=False):
        index = int(Path(clip_path).stem.split("_")[-1])
        hit = self.candidates[index]
        # The pinned SDK adds at most 2 seconds of leading context to the trimmed clip.
        offset = min(2.0, hit["start_time"])
        duration = hit["end_time"] - hit["start_time"]
        images = []
        try:
            with av.open(clip_path) as video:
                frames = iter(video.decode(video=0))
                for i in range(self.args.frames):
                    target = offset + duration * (i + 0.5) / self.args.frames
                    fr = next(
                        f for f in frames if f.time is not None and f.time >= target
                    )
                    if fr.time >= offset + duration:
                        raise ValueError("Frame outside candidate")
                    img = fr.to_image()
                    img.thumbnail((336, 224))
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=90)
                    images.append(base64.b64encode(buf.getvalue()).decode())
            prompt = (
                build_rerank_prompt(query)
                + "\nThe images are evenly spaced video frames in chronological order."
            )
            body = {
                "model": self.args.model,
                "stream": False,
                "format": RERANK_SCHEMA,
                "messages": [{"role": "user", "content": prompt, "images": images}],
                "options": {
                    "temperature": 0,
                    "seed": 42,
                    "num_predict": 90,
                    "num_ctx": 6144,
                },
            }
            req = urllib.request.Request(
                self.args.url + "/api/chat",
                json.dumps(body).encode(),
                {"Content-Type": "application/json"},
            )
            with self.http.open(req, timeout=240) as res:
                answer = json.load(res)
            score = parse_rerank_response(answer["message"]["content"])
            if score is None:
                raise ValueError("Invalid reranker response")
            return score
        except Exception as exc:
            self.errors.append(f"candidate {index}: {exc}")
            raise


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "input",
        type=Path,
        help="JSON with query and ordered SentrySearch service results",
    )
    parser.add_argument("--url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--frames", type=int, required=True, choices=range(2, 9))
    parser.add_argument("--limit", type=int, required=True)
    args = parser.parse_args()
    url = urlsplit(args.url)
    if (
        url.scheme != "http"
        or url.hostname != "127.0.0.1"
        or url.username
        or url.password
        or url.path
        or url.query
        or url.fragment
        or not url.port
    ):
        parser.error("Use http://127.0.0.1:<port> for local inference")
    data = json.loads(args.input.read_text(encoding="utf-8"))
    if not 1 <= args.limit <= 30 or not data["results"]:
        parser.error("Choose 1–30 candidates from a non-empty search")
    catalog = args.root.resolve()
    candidates = []
    for rank, hit in enumerate(data["results"][: args.limit], 1):
        path = (catalog / hit["sourceRef"]).resolve()
        a, b = float(hit["startSec"]), float(hit["endSec"])
        if (
            not path.is_relative_to(catalog)
            or not path.is_file()
            or not (0 <= a < b and math.isfinite(b))
        ):
            raise ValueError("Invalid candidate")
        candidates.append(
            {"source_file": str(path), "start_time": a, "end_time": b, "rank": rank}
        )
    model = LocalVision(args, candidates)
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as work:
        os.environ["PATH"] = work  # Select imageio-ffmpeg packaged with the service.
        results = rerank_results(data["query"], candidates, model, candidate_dir=work)
    if any("rerank_match" not in h for h in results):
        raise RuntimeError(
            f"Incomplete reranking, SDK fallback detected. {model.errors}"
        )
    output = [
        {
            "originalRank": h["rank"],
            "match": h["rerank_match"],
            "confidence": h["rerank_confidence"],
        }
        for h in results
    ]
    print(
        json.dumps(
            {
                "model": args.model,
                "query": data["query"],
                "frames": args.frames,
                "elapsedSec": round(time.monotonic() - started, 2),
                "results": output,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
