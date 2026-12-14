using System.Globalization;
using Harness.Core.Video;
using Harness.Infrastructure.Video;

namespace Harness.Api.Endpoints;

/// <summary>
/// matchRef → 재생 후보 목록과 후보별 영상 바이트(HTTP Range) (ADR-009).
/// sourceRef·파일 경로는 응답에 노출하지 않는다 (ARCHITECTURE §9). 후보는 순서 번호로만 가리킨다.
/// </summary>
internal static class MediaEndpoints
{
    public static void Map(WebApplication app)
    {
        app.MapGet("/api/media/{matchRef}/sources", async (string matchRef, IMatchRefStore store, MediaManifestCatalog catalog, TimeProvider clock, CancellationToken ct) =>
        {
            var entry = await FindAsync(matchRef, store, catalog, clock, ct).ConfigureAwait(false);
            if (entry is null)
            {
                return ApiProblems.NotFound("영상이 없거나 만료되었다.");
            }

            var sources = entry.Playback
                .Select((p, i) => new MediaSource($"/api/media/{matchRef}/{i.ToString(CultureInfo.InvariantCulture)}", p.MimeType))
                .ToList();
            return Results.Ok(new MediaSources(entry.DurationSec, sources));
        })
        .WithName("GetMediaSources")
        .Produces<MediaSources>()
        .ProducesProblem(StatusCodes.Status404NotFound);

        app.MapGet("/api/media/{matchRef}/{index:int}", async (string matchRef, int index, IMatchRefStore store, MediaManifestCatalog catalog, TimeProvider clock, CancellationToken ct) =>
        {
            var entry = await FindAsync(matchRef, store, catalog, clock, ct).ConfigureAwait(false);
            if (entry is null || index < 0 || index >= entry.Playback.Count)
            {
                return ApiProblems.NotFound("영상이 없거나 만료되었다.");
            }

            var variant = entry.Playback[index];
            var video = catalog.Resolve(variant);
            return video is null
                ? ApiProblems.NotFound("영상 파일을 찾을 수 없다.")
                : Results.File(video.FullPath, MediaManifestCatalog.ContentType(variant), enableRangeProcessing: true);
        })
        .WithName("GetMedia")
        .Produces(StatusCodes.Status200OK, contentType: "video/webm", additionalContentTypes: ["video/mp4"])
        .Produces(StatusCodes.Status206PartialContent, contentType: "video/webm", additionalContentTypes: ["video/mp4"])
        .ProducesProblem(StatusCodes.Status404NotFound);
    }

    private static async Task<MediaEntry?> FindAsync(
        string matchRef, IMatchRefStore store, MediaManifestCatalog catalog, TimeProvider clock, CancellationToken ct)
    {
        if (!MatchRefs.IsWellFormed(matchRef))
        {
            return null;
        }

        var record = await store.GetAsync(matchRef, ct).ConfigureAwait(false);
        return record is null || record.ExpiresAt <= clock.GetUtcNow() ? null : catalog.Find(record.SourceRef);
    }
}
