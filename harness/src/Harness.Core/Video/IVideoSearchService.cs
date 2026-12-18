namespace Harness.Core.Video;

/// <summary>sentrysearch-service 경계 (CONTRACTS §3).</summary>
public interface IVideoSearchService
{
    Task<VideoSearchResponse> SearchTextAsync(string query, int topK, string? scenario, CancellationToken ct, bool scoreAllChunks = false, bool highlights = false, IReadOnlySet<string>? sources = null);
}

public sealed record DetailSearch(IVideoSearchService Client);

public sealed record VideoSearchHit(string SourceRef, double StartSec, double EndSec, double Score);

public sealed record VideoIndexInfo(string Backend, string Model, string Collection);

public sealed record VideoSearchResponse(IReadOnlyList<VideoSearchHit> Results, VideoIndexInfo Index, long ElapsedMs)
{
    public string[]? Evidence { get; init; }
}
