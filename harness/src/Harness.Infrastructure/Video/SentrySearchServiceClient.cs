using Harness.Core.Services;
using Harness.Core.Video;
using Harness.Infrastructure.Services;

namespace Harness.Infrastructure.Video;

/// <summary>sentrysearch-service HTTP 클라이언트 (contracts/sentrysearch-service.openapi.json).</summary>
public sealed class SentrySearchServiceClient(HttpClient client) : IVideoSearchService
{
    private const string Service = "sentrysearch-service";

    public async Task<VideoSearchResponse> SearchTextAsync(string query, int topK, string? scenario, CancellationToken ct, bool scoreAllChunks = false, bool highlights = false, IReadOnlySet<string>? sources = null)
    {
        var response = await ServiceHttp.SendAsync<SearchResponseDto>(
            client, Service, HttpMethod.Post, "v1/search/text", new SearchRequestDto(query, topK, scoreAllChunks, highlights, sources), scenario, ct).ConfigureAwait(false);
        if (response.ElapsedMs < 0)
        {
            throw new ServiceCallException(Service, ServiceFailureKind.InvalidResponse, $"{Service}: elapsedMs가 음수다.");
        }

        return new VideoSearchResponse(
            [.. response.Results.Select(r => new VideoSearchHit(r.SourceRef, r.StartSec, r.EndSec, r.Score))],
            new VideoIndexInfo(response.Index.Backend, response.Index.Model, response.Index.Collection),
            response.ElapsedMs);
    }

    private sealed record SearchRequestDto(string Query, int TopK, bool ScoreAllChunks, bool Highlights, IReadOnlySet<string>? Sources);

    private sealed record SearchResultDto(string SourceRef, double StartSec, double EndSec, double Score);

    private sealed record IndexDto(string Backend, string Model, string Collection);

    private sealed record SearchResponseDto(SearchResultDto[] Results, IndexDto Index, long ElapsedMs);
}
