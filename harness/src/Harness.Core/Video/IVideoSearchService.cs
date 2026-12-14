namespace Harness.Core.Video;

/// <summary>sentrysearch-service 경계 (CONTRACTS §3).</summary>
public interface IVideoSearchService
{
    Task<VideoSearchResponse> SearchTextAsync(string query, int topK, string? scenario, CancellationToken ct);
}

public sealed record VideoSearchHit(string SourceRef, double StartSec, double EndSec, double Score);

public sealed record VideoIndexInfo(string Backend, string Model, string Collection);

public sealed record VideoSearchResponse(IReadOnlyList<VideoSearchHit> Results, VideoIndexInfo Index, long ElapsedMs);
