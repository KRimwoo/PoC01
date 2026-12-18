using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using Harness.Core.Generations;

namespace Harness.Core.Video;

public sealed record DetailSummary(int Scanned, double Cutoff, int Retained);

public sealed record CombinedSearch(VideoSearchResponse Response, int Scanned, int Candidates,
    int WithFlight, double Cutoff, string Condition, string Explanation, DetailSummary? Detail = null);

public sealed partial class FlightIndex
{
    public bool HasRecords => series.Count > 0;

    // A clip is evidence at chunk resolution. Never borrow telemetry from a neighbouring chunk.
    private FlightSeries? Clip(VideoSearchHit hit)
    {
        if (!series.TryGetValue(hit.SourceRef, out var f)) return null;
        var first = Array.BinarySearch(f.Times, hit.StartSec);
        if (first < 0) first = ~first;
        var end = Array.BinarySearch(f.Times, hit.EndSec);
        end = end < 0 ? ~end : end + 1;
        if (end - first < 2) return null;
        return new FlightSeries(f.SourceRef, f.Times[first..end], f.Altitudes[first..end], f.VehicleAvailable[first..end]);
    }

    private static (double Cutoff, List<VideoSearchHit> Hits) SelectScenes(IReadOnlyList<VideoSearchHit> all)
    {
        if (all.Count == 0)
            throw new WorkflowFailureException(FailureCodes.SearchFailed, "비교할 영상 인덱스가 없습니다.");
        var mean = all.Average(h => h.Score);
        var deviation = Math.Sqrt(all.Average(h => Math.Pow(h.Score - mean, 2)));
        var cutoff = mean + deviation;
        return (cutoff, all.Where(h => deviation > 0 && h.Score >= cutoff).ToList());
    }

    // Join only continuous coverage within one parent. A gap cannot be used for a 10 s change.
    private static IEnumerable<VideoSearchHit> Intersections(VideoSearchHit parent, IEnumerable<VideoSearchHit> sorted)
    {
        VideoSearchHit? span = null;
        foreach (var hit in sorted)
        {
            var start = Math.Max(hit.StartSec, parent.StartSec);
            var end = Math.Min(hit.EndSec, parent.EndSec);
            if (start >= end) continue;
            if (span is null || start > span.EndSec)
            {
                if (span is not null) yield return span;
                span = hit with { StartSec = start, EndSec = end };
            }
            else
            {
                span = span with { EndSec = Math.Max(span.EndSec, end), Score = Math.Min(span.Score, hit.Score) };
            }
        }
        if (span is not null) yield return span;
    }

    public CombinedSearch Combine(string condition, int topK, VideoSearchResponse visual, VideoSearchResponse? fine = null)
    {
        var timer = Stopwatch.StartNew();
        var threshold = Threshold().Match(condition);
        var rise = Regex.IsMatch(condition, "상승|올라|오른|높아");
        var fall = Regex.IsMatch(condition, "하강|급강하|내려|낮아|떨어");
        var gap = condition.Contains("차량", StringComparison.Ordinal) && Regex.IsMatch(condition, "끊|누락|비어|없|중단");
        var change = Regex.IsMatch(condition, "변화|변동|달라|변한|바뀐");
        var extreme = Regex.IsMatch(condition, "낮|최저|높|최고");
        if (Threshold().Count(condition) > 1 || (rise && fall) ||
            (threshold.Success && (rise || fall || gap || change)) || (gap && (rise || fall || change)) ||
            !(threshold.Success || rise || fall || change || gap || extreme))
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "현재 장면과 함께 비교할 수 있는 비행 조건은 한 가지입니다. 고도 기준이나 상승·하강을 지정하세요.");

        var label = threshold.Success ? "고도 " + threshold.Value : gap ? "차량 기록 누락" :
            rise ? "약 10초 순상승량" : fall ? "약 10초 순하강량" : change ? "약 10초 고도 변화량" :
            Regex.IsMatch(condition, "낮|최저") ? "최저 고도" : "최고 고도";
        var all = visual.Results;
        var (cutoff, candidates) = SelectScenes(all);
        var linked = candidates.Where(h => series.ContainsKey(h.SourceRef)).ToList();
        var windows = new List<(VideoSearchHit Parent, VideoSearchHit Window)>();
        DetailSummary? detail = null;
        if (fine is null)
        {
            windows.AddRange(linked.Select(h => (h, h)));
        }
        else
        {
            if (fine.Index.Model != visual.Index.Model || fine.Index.Backend != visual.Index.Backend ||
                fine.Results.Any(h => h.EndSec - h.StartSec > 12.001))
                throw new WorkflowFailureException(FailureCodes.SearchResponseInvalid, "세부 인덱스 모델 또는 12초 구간 설정을 확인하세요.");
            var (minimum, selectedScenes) = SelectScenes(fine.Results);
            var byVideo = selectedScenes.OrderBy(h => h.StartSec).ToLookup(h => h.SourceRef);
            foreach (var parent in linked)
                foreach (var window in Intersections(parent, byVideo[parent.SourceRef]))
                    windows.Add((parent, window));
            detail = new(fine.Results.Count, minimum, windows.DistinctBy(w => w.Parent).Count());
        }
        var matches = new List<FlightMatch>();
        foreach (var (parent, chunk) in windows)
        {
            var clip = Clip(chunk);
            if (clip is null) continue;
            var local = SearchWithin(condition, topK, [clip])!;
            for (var i = 0; i < local.Results.Count; i++)
            {
                var hit = local.Results[i];
                if (hit.SourceRef != chunk.SourceRef || hit.StartSec < chunk.StartSec || hit.EndSec > chunk.EndSec ||
                    hit.EndSec <= hit.StartSec || parent.Score < cutoff || local.Evidence is null)
                    throw new WorkflowFailureException(FailureCodes.SearchResponseInvalid, "장면과 비행 기록의 근거가 일치하지 않습니다.");
                var basis = fine is null ? "영상 유사도" :
                    string.Create(CultureInfo.InvariantCulture, $"영상 {parent.Score:F4} · 세부 최저 유사도");
                var evidence = string.Create(CultureInfo.InvariantCulture,
                    $"{basis} {chunk.Score:F4} ({chunk.StartSec:F1}–{chunk.EndSec:F1}초) · {local.Evidence[i]}");
                matches.Add(new FlightMatch(hit, evidence));
            }
        }

        var take = Regex.IsMatch(condition, "가장|제일|하나만") ? 1 : topK;
        var selected = matches.OrderByDescending(m => m.Hit.Score)
            .DistinctBy(m => (m.Hit.SourceRef, m.Hit.StartSec, m.Hit.EndSec)).Take(take).ToArray();
        var explanation = candidates.Count == 0 ? "상대 유사도로 구분할 수 있는 장면 후보가 없습니다." :
            linked.Count == 0 ? "장면 후보에 연결된 비행 기록이 없어 조건을 확인할 수 없습니다." :
            detail?.Retained == 0 ? "세부 장면 기준을 통과한 구간이 없습니다." :
            detail is not null && selected.Length == 0 ? "세부 구간 안에서 조건을 확인할 수 없습니다. 상승·하강 비교에는 연속 10초가 필요합니다." :
            detail is not null ? "두 검색에서 공통으로 선택된 시간 안에서 비행 기록을 비교했습니다. 장면은 표본 프레임으로 추정합니다." :
            selected.Length == 0 ? "기록이 있는 후보 안에서 조건을 만족하는 구간을 찾지 못했습니다." :
            "장면 후보 안에서 실측 조건을 확인했습니다. 개별 프레임의 장면 일치는 보장하지 않습니다.";
        var response = new VideoSearchResponse(selected.Select(m => m.Hit).ToArray(), visual.Index,
            visual.ElapsedMs + (fine?.ElapsedMs ?? 0) + timer.ElapsedMilliseconds)
        { Evidence = selected.Select(m => m.Evidence).ToArray() };
        return new(response, all.Count, candidates.Count, linked.Count, cutoff, label, explanation, detail);
    }
}
