using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using Harness.Core.Generations;

namespace Harness.Core.Video;

public sealed record MotionWindow(string SourceRef, double StartSec, double EndSec, string Direction,
    double ScalePct, int Valid, int Agree);

public sealed record MotionResult(VideoSearchResponse Response, int Analyzed, int Unknown, int Videos);

/// <summary>영상에서만 계산한 10초 단위 화면 축척 변화. 고도나 상승 속도의 측정값이 아니다.</summary>
public sealed class MotionIndex
{
    private readonly ILookup<string, MotionWindow> windows;

    public MotionIndex(IEnumerable<MotionWindow> entries, IMediaCatalog media)
    {
        windows = entries.ToLookup(w => w.SourceRef, StringComparer.Ordinal);
        foreach (var group in windows)
        {
            var duration = media.Find(group.Key)?.DurationSec ?? throw new InvalidDataException("영상 추정 원본 누락");
            double last = 0;
            foreach (var w in group)
            {
                if (!double.IsFinite(w.StartSec) || !double.IsFinite(w.EndSec) || w.StartSec != last ||
                    w.EndSec - w.StartSec != 10 || w.EndSec > duration + 0.05 || !double.IsFinite(w.ScalePct) ||
                    w.Valid is < 0 or > 20 || w.Agree < 0 || w.Agree > w.Valid ||
                    w.Direction is not ("up" or "down" or "unknown") ||
                    (w.Direction != "unknown" && (w.Valid < 18 || w.Agree < 14 ||
                        (w.Direction == "up" ? w.ScalePct >= 0 : w.ScalePct <= 0))))
                    throw new InvalidDataException("영상 추정 구간 오류");
                last = w.EndSec;
            }
        }
    }

    public bool Available => windows.Count > 0;

    public static bool IsDirectional(string text) => Regex.IsMatch(text, "상승|하강|오르|오른|올라|내려|낮아|높아|떨어");

    public bool Has(string sourceRef) => windows.Contains(sourceRef);

    public static bool IsRequested(string text) =>
        Regex.IsMatch(text, "영상만|영상으로만|영상 기반|기록 없이|메타데이터 없이|처럼 보|같아 보|것 같|듯한") &&
        Regex.IsMatch(text, "고도|상승|하강|오르|올라|내려|낮아|높아");

    public MotionResult Search(string text, int topK, IReadOnlySet<string>? sources = null)
    {
        var timer = Stopwatch.StartNew();
        var up = Regex.IsMatch(text, "상승|올라|오른|오르|높아");
        var down = Regex.IsMatch(text, "하강|내려|낮아|떨어");
        if (up == down || Regex.IsMatch(text, @"\d+\s*(m|미터|초|분)|최고|최저|몇\s*미터|정확한|실측|이상|이하|초과|미만|중에서|(?:보이는|나오는|찍힌)\s*(?:장면|구간|영상)?\s*중", RegexOptions.IgnoreCase))
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "영상 추정은 상승 또는 하강 한 방향만 지원하며 실제 높이나 속도는 알 수 없습니다.");
        var video = Regex.Match(text, @"DJI[ _]?(\d{4})", RegexOptions.IgnoreCase);
        var groups = windows.Where(g => sources is null || sources.Contains(g.Key)).Where(g => !video.Success ||
            g.Key.Contains("DJI_" + video.Groups[1].Value + "_", StringComparison.OrdinalIgnoreCase)).ToArray();
        if (groups.Length == 0)
            throw new WorkflowFailureException(FailureCodes.SearchFailed, "대상 영상의 움직임 분석 자료가 없습니다.");
        var all = groups.SelectMany(g => g).ToArray();
        var count = Regex.IsMatch(text, "가장|제일|하나만") ? 1 : topK;
        var selected = all.Where(w => w.Direction == (up ? "up" : "down"))
            .OrderByDescending(w => Math.Abs(w.ScalePct)).Take(count).ToArray();
        var hits = selected.Select(w => new VideoSearchHit(w.SourceRef, w.StartSec, w.EndSec, Math.Abs(w.ScalePct))).ToArray();
        var evidence = selected.Select(w => string.Create(CultureInfo.InvariantCulture,
            $"영상 추정 · {(up ? "상승" : "하강")} 후보 · 10초간 화면 축척 {w.ScalePct:+0.0;-0.0}% · 방향 일치 {w.Agree}/{w.Valid}회")).ToArray();
        return new(new VideoSearchResponse(hits, new("motion", "OpenCV · Optical Flow", "scale-10s"),
            timer.ElapsedMilliseconds)
        { Evidence = evidence }, all.Length, all.Count(w => w.Direction == "unknown"), groups.Length);
    }
}
