using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using Harness.Core.Generations;

namespace Harness.Core.Video;

public sealed record FlightSeries(string SourceRef, double[] Times, double[] Altitudes, bool[] VehicleAvailable, string? SourceFormat = null);
public sealed record FlightPoint(double Second, double Altitude, bool VehicleAvailable);
public sealed record FlightMatch(VideoSearchHit Hit, string Evidence);

/// <summary>영상과 시간축이 일치하는 실측 기록. 입력은 수집 시 검증한 로컬 데이터만 사용한다.</summary>
public sealed partial class FlightIndex
{
    private readonly Dictionary<string, FlightSeries> series = new(StringComparer.Ordinal);

    public FlightIndex(IEnumerable<FlightSeries> flights, IMediaCatalog catalog)
    {
        foreach (var f in flights)
        {
            var duration = catalog.Find(f.SourceRef)?.DurationSec ?? throw new InvalidDataException("비행 영상 누락");
            if (f.Times.Length < 2 || f.Times.Length != f.Altitudes.Length || f.Times.Length != f.VehicleAvailable.Length ||
                f.Times[0] < 0 || f.Times[0] > 0.1 || Math.Abs(f.Times[^1] - duration) > 0.1 ||
                f.Times.Where((t, i) => !double.IsFinite(t) || !double.IsFinite(f.Altitudes[i]) ||
                    i > 0 && (t <= f.Times[i - 1] || t - f.Times[i - 1] > 0.1)).Any())
            {
                throw new InvalidDataException("비행 기록 시간축 오류");
            }

            series.Add(f.SourceRef, f);
        }
    }

    public FlightIndex Within(IReadOnlySet<string> sources, IMediaCatalog media) =>
        new(series.Values.Where(f => sources.Contains(f.SourceRef)), media);

    public string? SourceFormat(string sourceRef) => series.GetValueOrDefault(sourceRef)?.SourceFormat;

    public bool Has(string sourceRef) => series.ContainsKey(sourceRef);

    public List<FlightPoint>? Points(string sourceRef, double start, double end)
    {
        if (!series.TryGetValue(sourceRef, out var f)) return null;
        var points = new List<FlightPoint>();
        for (var i = 0; i < f.Times.Length; i++)
        {
            var t = f.Times[i];
            if (t < start || t > end) continue;
            if (points.Count == 0 || t - points[^1].Second >= 0.2 || points[^1].VehicleAvailable != f.VehicleAvailable[i] ||
                i == f.Times.Length - 1 || f.Times[i + 1] > end)
            {
                points.Add(new(t, f.Altitudes[i], f.VehicleAvailable[i]));
            }
        }

        return points.Count > 1 ? points : null;
    }

    [GeneratedRegex(@"(\d+(?:\.\d+)?)\s*(?:m|미터)(?:를|을|가|이)?\s*(이상|이하|초과|미만|넘|보다 높|보다 낮)", RegexOptions.IgnoreCase)]
    private static partial Regex Threshold();

    public static bool IsMeasurement(string text) => Regex.IsMatch(text, "고도|상승|하강|급강하|급상승") ||
        Threshold().IsMatch(text) || (text.Contains("차량", StringComparison.Ordinal) && Regex.IsMatch(text, "끊|누락|비어|없|중단"));

    public static string? SceneQuery(string text, string? proposed)
    {
        if (!IsMeasurement(text)) return null;
        var scene = proposed?.Trim();
        if (string.IsNullOrEmpty(scene) || scene.Length > 500 || !text.Contains(scene, StringComparison.Ordinal) ||
            IsMeasurement(scene) || Regex.IsMatch(scene, @"^(장면|구간|영상|드론|비행|차량|기록|상승|하강|변화|범위)$"))
            scene = null;

        // Restore an explicit scene span when a small model skips it or copies an example.
        var match = Regex.Match(text, @"([^,，]+?(?:보이는|보이면서|나오는|등장하는|찍힌|촬영된|있는)(?:\s*(?:장면|구간|영상))?)\s*(?:중|에서|가운데|,|고도)");
        if (match.Success && !IsMeasurement(match.Groups[1].Value))
            scene = match.Groups[1].Value.Trim();
        var during = Regex.Match(text, @"^(.+?(?:지나는|보일|보이는|통과하는|나오는))\s*(?:동안|때|구간에서|장면에서)");
        if (during.Success && !IsMeasurement(during.Groups[1].Value))
            scene = during.Groups[1].Value.Trim();
        if (scene is null && Regex.IsMatch(text, @"보이[는면]|보일|지나는|나오는|등장하|찍힌|촬영[한된]|(?:장면|영상)\s*중|이면서|동시에"))
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "장면과 비행 조건을 구분하지 못했습니다. ‘주차장이 보이는 장면 중 고도 400m 이상’처럼 입력하세요.");
        if (scene?.Length > 500)
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "장면 조건이 너무 깁니다.");
        return scene;
    }

    public (double Peak, double Change)? AltitudeRange(VideoSearchHit hit)
    {
        var clip = Clip(hit);
        if (clip is null || clip.VehicleAvailable.Contains(false)) return null;
        return (clip.Altitudes.Max(), clip.Altitudes[^1] - clip.Altitudes[0]);
    }

    public FlightMatch? Peak(VideoSearchHit hit)
    {
        var clip = Clip(hit);
        if (clip is null) return null;
        var peak = clip.Altitudes.Max();
        var second = clip.Times[Array.IndexOf(clip.Altitudes, peak)];
        return new(hit with { Score = peak }, $"구간 최고 고도 {peak:F1} m · {second:F2}초");
    }

    public VideoSearchResponse? Search(string text, int topK) => SearchWithin(text, topK, series.Values);

    private static VideoSearchResponse? SearchWithin(string text, int topK, IEnumerable<FlightSeries> records)
    {
        if (!IsMeasurement(text)) return null;
        var timer = Stopwatch.StartNew();
        var threshold = Threshold().Match(text);
        var gap = text.Contains("차량", StringComparison.Ordinal) && Regex.IsMatch(text, "끊|누락|비어|없|중단");
        var up = Regex.IsMatch(text, "상승|올라|오른|높아");
        var down = Regex.IsMatch(text, "하강|급강하|내려|낮아|떨어");
        var change = up || down || Regex.IsMatch(text, "변화|변동|달라|변한|바뀐");
        var hits = new List<FlightMatch>();
        var video = Regex.Match(text, @"(?:DJI[ _]?)?(?<!\d)1\d{3}(?!\d|\s*(?:m|미터))", RegexOptions.IgnoreCase);
        foreach (var f in records)
        {
            if (video.Success && !f.SourceRef.Contains(video.Value[^4..], StringComparison.Ordinal)) continue;
            var t = f.Times;
            var h = f.Altitudes;
            if (gap || threshold.Success)
            {
                var limit = gap ? 0 : double.Parse(threshold.Groups[1].Value, CultureInfo.InvariantCulture);
                bool Accept(int i) => gap ? !f.VehicleAvailable[i] : threshold.Groups[2].Value switch
                {
                    "이상" => h[i] >= limit,
                    "이하" => h[i] <= limit,
                    "미만" or "보다 낮" => h[i] < limit,
                    _ => h[i] > limit,
                };
                for (var i = 0; i < t.Length; i++)
                {
                    if (!Accept(i)) continue;
                    var first = i;
                    while (i + 1 < t.Length && Accept(i + 1)) i++;
                    var end = i + 1 < t.Length ? t[i + 1] : t[i];
                    if (end <= t[first]) continue;
                    var label = gap ? "차량 기록 없음" : $"고도 {threshold.Value}";
                    hits.Add(new(new(f.SourceRef, t[first], end, end - t[first]), $"{label} · {end - t[first]:F1}초"));
                }
            }
            else if (change)
            {
                // 모든 가능한 시작점에서 10초간의 순변화량을 비교한다.
                var best = 0.0;
                int left = 0, right = 0;
                for (int i = 0, j = 0; i < t.Length; i++)
                {
                    while (j < t.Length && t[j] < t[i] + 10) j++;
                    if (j == t.Length) break;
                    var delta = h[j] - h[i];
                    var value = up ? delta : down ? -delta : Math.Abs(delta);
                    if (value <= best) continue;
                    (best, left, right) = (value, i, j);
                }

                if (best > 0)
                    hits.Add(new(new(f.SourceRef, t[left], t[right], best), $"10초간 {h[left]:F1} → {h[right]:F1} m"));
            }
            else
            {
                var low = Regex.IsMatch(text, "낮|최저");
                hits.Add(new(new(f.SourceRef, t[0], t[^1], low ? -h.Min() : h.Max()), $"고도 {h.Min():F1} ~ {h.Max():F1} m"));
            }
        }

        var take = Regex.IsMatch(text, "가장|제일|하나만") ? 1 : topK;
        var results = hits.OrderByDescending(m => m.Hit.Score).Take(take).ToArray();
        return new(results.Select(m => m.Hit).ToArray(), new("telemetry", "비행 기록", "time-series"), timer.ElapsedMilliseconds)
        {
            Evidence = results.Select(m => m.Evidence).ToArray(),
        };
    }
}
