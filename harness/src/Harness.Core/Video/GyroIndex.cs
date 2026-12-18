namespace Harness.Core.Video;

public sealed record GyroSample(double StartSec, double EndSec, double Rotation, double Jitter);

/// <summary>검색 순위와 무관하게 해당 영상의 같은 구간에 대한 기록만 연결한다.</summary>
public sealed class GyroIndex
{
    private readonly Dictionary<string, Dictionary<(double, double), GyroSample>> records = new(StringComparer.Ordinal);

    public GyroIndex(IReadOnlyDictionary<string, GyroSample[]> entries, IMediaCatalog media)
    {
        foreach (var (source, samples) in entries)
        {
            var entry = media.Find(source) ?? throw new InvalidDataException("자이로 기록 원본 영상 누락");
            if (samples is not { Length: > 0 }) throw new InvalidDataException("자이로 기록이 없습니다.");
            var byTime = new Dictionary<(double, double), GyroSample>();
            records.Add(source, byTime);
            double last = 0;
            foreach (var w in samples)
            {
                if (w is null || !double.IsFinite(w.StartSec) || !double.IsFinite(w.EndSec) ||
                    w.StartSec < last || w.EndSec <= w.StartSec || w.EndSec > entry.DurationSec ||
                    !double.IsFinite(w.Rotation) || w.Rotation < 0 || !double.IsFinite(w.Jitter) || w.Jitter < 0)
                    throw new InvalidDataException("자이로 기록 구간 오류");
                byTime.Add((w.StartSec, w.EndSec), w);
                last = w.EndSec;
            }
        }
    }

    public bool Has(string source) => records.ContainsKey(source);
    public GyroSample? Find(string source, double start, double end) =>
        records.GetValueOrDefault(source)?.GetValueOrDefault((start, end));
}
