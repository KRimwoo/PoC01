using System.Globalization;
using System.Text.RegularExpressions;
using Harness.Core.Generations;
using Harness.Core.Workflows;

namespace Harness.Core.Video;

internal sealed record PreviousResults(string Action, int Count, VideoSearchResponse Response)
{
    private static WorkflowFailureException Reject(string message) => new(FailureCodes.IntentRejected, message);

    public static async Task<PreviousResults?> ResolveAsync(WorkflowContext context, IMatchRefStore store,
        IMediaCatalog media, FlightIndex? flights, DateTimeOffset now, CancellationToken ct)
    {
        var text = context.Generation.RequestText;
        var rank = Regex.Match(text, @"(?<!\d)(첫|두|세|네|다섯|\d+)\s*(?:번째|번(?!째)|위)");
        var expand = Regex.Match(text, @"앞뒤(?:로)?\s*(\d+)\s*초");
        var refers = Regex.IsMatch(text, @"(?:^|\s)(?:이\s*중|그\s*중|여기서|이전\s*결과|방금|앞뒤)");
        if (!refers && !rank.Success) return null;
        var peak = Regex.IsMatch(text, "최고 고도|고도.{0,12}(높|최고)") && !Regex.IsMatch(text, @"\d+\s*(m|미터)");
        if ((!peak && !rank.Success && !expand.Success) || (peak && (rank.Success || expand.Success)) ||
            (FlightIndex.IsMeasurement(text) && !peak) || Regex.IsMatch(text, "보이는|찍힌|나오는|상승|하강|최저"))
            throw Reject("이전 결과에서는 순번 선택, 최고 고도 비교, 앞뒤 구간 확장을 한 번에 하나씩 요청하세요.");

        var snapshot = await context.PreviousResultAsync(ct).ConfigureAwait(false);
        var rows = snapshot?.Messages.FirstOrDefault()?["createSurface"]?["dataModel"]?["results"]?.AsArray();
        if (snapshot is null || rows is null || rows.Count == 0)
            throw Reject("이 세션에 참고할 직전 결과가 없습니다. 먼저 장면을 검색하세요.");
        var candidates = new List<VideoSearchHit>();
        foreach (var row in rows)
        {
            var item = await store.GetAsync((string)row!["matchRef"]!, ct).ConfigureAwait(false);
            if (item is null || item.SessionId != context.Generation.SessionId ||
                item.GenerationId != snapshot.GenerationId || item.ExpiresAt <= now)
                throw Reject("이전 결과가 만료되었거나 확인되지 않습니다. 다시 검색하세요.");
            if (context.Generation.Sources is { } sources && !sources.Contains(item.SourceRef))
                throw Reject("검색 대상이 변경되었습니다. 선택한 영상에서 새 검색을 시작하세요.");
            candidates.Add(new(item.SourceRef, item.StartSec, item.EndSec, item.Score));
        }

        PreviousResults Result(string action, VideoSearchHit hit, string evidence) =>
            new(action, rows.Count, new VideoSearchResponse([hit], new("previous", action, "session"), 0)
            { Evidence = [evidence] });

        if (peak)
        {
            var measured = candidates.Select(h => flights?.Peak(h)).OfType<FlightMatch>().ToList();
            var best = measured.MaxBy(m => m.Hit.Score) ?? throw Reject("이전 후보에 연결된 비행 기록이 없습니다.");
            return Result("최고 고도 비교", best.Hit, $"기록 연결 {measured.Count}/{rows.Count}건 · {best.Evidence}");
        }

        var number = rank.Groups[1].Value switch
        {
            "첫" => 1,
            "두" => 2,
            "세" => 3,
            "네" => 4,
            "다섯" => 5,
            _ => int.TryParse(rank.Groups[1].Value, CultureInfo.InvariantCulture, out var n) ? n : 0,
        };
        if (!rank.Success && rows.Count == 1) number = 1;
        if (number < 1 || number > rows.Count)
            throw Reject($"직전 결과는 {rows.Count}건입니다. 펼칠 순번을 지정하세요.");
        var selected = candidates[number - 1];
        if (!expand.Success)
        {
            var basis = (string?)rows[number - 1]!["evidence"] ?? $"영상 유사도 {selected.Score:F4}";
            var evidence = $"이전 {number}위 · {basis}";
            return Result("순번 선택", selected, evidence[..Math.Min(150, evidence.Length)]);
        }

        if (!int.TryParse(expand.Groups[1].Value, CultureInfo.InvariantCulture, out var seconds) || seconds < 1)
            throw Reject("확장할 시간을 초 단위로 입력하세요.");
        var duration = media.Find(selected.SourceRef)?.DurationSec ?? throw Reject("영상을 찾을 수 없습니다.");
        var extended = selected with { StartSec = Math.Max(0, selected.StartSec - seconds), EndSec = Math.Min(duration, selected.EndSec + seconds) };
        return Result("재생 구간 확장", extended, $"기존 {selected.StartSec:F2}–{selected.EndSec:F2}초 · 앞뒤 {seconds}초 요청 · 영상 길이 내 확장");
    }
}
