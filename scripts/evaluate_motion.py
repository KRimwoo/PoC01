"""Compare frozen video-only predictions with separate flight data, in meters."""
import argparse
import bisect
import collections
import json
from pathlib import Path


def evaluate(predictions, flights, threshold):
    records = {f['SourceRef']: f for f in flights}
    counts = collections.defaultdict(collections.Counter)
    for w in predictions:
        ref = w['SourceRef']
        if ref not in records:
            counts[ref]['unlabeled'] += 1
            continue
        f = records[ref]
        times = f['Times']
        heights = []
        for sec in (w['StartSec'], w['EndSec']):
            i = bisect.bisect_left(times, sec)
            if i >= len(times) or abs(times[i]-sec) > 0.1:
                raise ValueError(f'Unaligned telemetry at {ref} {sec}')
            heights.append(f['Altitudes'][i])
        delta = heights[1] - heights[0]
        actual = 'up' if delta >= threshold else 'down' if delta <= -threshold else 'small'
        counts[ref][actual + '/' + w['Direction']] += 1
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('predictions', type=Path)
    parser.add_argument('flights', type=Path)
    parser.add_argument('--meters', type=float, required=True)
    args = parser.parse_args()
    if not 0 < args.meters < float('inf'):
        parser.error('meters must be finite and positive')
    result = evaluate(json.loads(args.predictions.read_text()), json.loads(args.flights.read_text()), args.meters)
    print(json.dumps(result, indent=2, sort_keys=True))
