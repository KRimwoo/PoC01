"""Build the optional local flight-series index from downloaded AirLock+ CSVs.

python3 scripts/prepare_airlock.py <telemetry/synchronized> <media-manifest.json> <output.json>
Only the elapsed time, drone altitude, and vehicle data availability leave the CSV.
"""
import csv
import json
import math
import sys
from pathlib import Path


def prepare(folder, manifest):
    result = []
    for entry in manifest["items"]:
        ref = entry["sourceRef"]
        if not ref.startswith("airlock/") or not ref.endswith("_1080p.mp4"):
            continue
        name = Path(ref).stem.removesuffix("_1080p")
        with (folder / (name + ".csv")).open(encoding="utf-8-sig") as stream:
            samples = []
            for row in csv.DictReader(stream):
                t = float(row["video_time_s"])
                altitude = float(row["drone_altitude_m"])
                status = row["vehicle_data_status"]
                if (not math.isfinite(t) or not math.isfinite(altitude) or t < 0 or
                        samples and t <= samples[-1][0] or
                        status not in ("exact", "interpolated", "unavailable")):
                    raise ValueError(f"{name}: invalid telemetry at {t}")
                samples.append((t, altitude, status != "unavailable"))
        duration = entry["probe"]["durationSec"]
        if not samples or samples[0][0] > 0.1 or abs(samples[-1][0] - duration) > 0.1:
            raise ValueError(f"{name}: video/telemetry duration mismatch")
        result.append(dict(SourceRef=ref, SourceFormat="CSV", Times=[r[0] for r in samples],
                           Altitudes=[r[1] for r in samples], VehicleAvailable=[r[2] for r in samples]))
    if not result:
        raise ValueError("No airlock/*_1080p.mp4 in media manifest")
    return result


if __name__ == "__main__":
    data = prepare(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
    Path(sys.argv[3]).write_text(json.dumps(data, allow_nan=False, separators=(",", ":")))
    print(len(data), "videos,", sum(len(v["Times"]) for v in data), "samples")
