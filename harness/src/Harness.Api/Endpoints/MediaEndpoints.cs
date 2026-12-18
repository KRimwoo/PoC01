using System.Text;
using System.Security.Cryptography;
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
        app.MapGet("/api/library", (MediaManifestCatalog catalog, FlightIndex flights, MotionIndex motion, GyroIndex gyro) =>
            catalog.Items.Select(entry => new LibraryVideo(LibraryId(entry.SourceRef), entry.Title, entry.DurationSec, flights.Has(entry.SourceRef), motion.Has(entry.SourceRef), flights.SourceFormat(entry.SourceRef), gyro.Has(entry.SourceRef))).ToArray())
            .WithName("GetLibrary");

        app.MapGet("/api/library/{id}/play", IResult (string id, MediaManifestCatalog catalog) =>
        {
            var entry = catalog.Items.FirstOrDefault(e => LibraryId(e.SourceRef) == id);
            if (entry is null || catalog.Resolve(entry.Playback[0]) is not { } file)
                return ApiProblems.NotFound("영상을 찾을 수 없습니다.");
            return Results.File(file.FullPath, MediaManifestCatalog.ContentType(entry.Playback[0]), enableRangeProcessing: true);
        })
        .WithName("PlayLibraryVideo")
        .Produces(200, contentType: "video/webm", additionalContentTypes: ["video/mp4"])
        .Produces(206, contentType: "video/webm", additionalContentTypes: ["video/mp4"])
        .ProducesProblem(404);

        app.MapGet("/api/library/{id}/preview", IResult (string id, MediaManifestCatalog catalog) =>
        {
            var entry = catalog.Items.FirstOrDefault(e => LibraryId(e.SourceRef) == id);
            return entry is not null && catalog.PreviewPath(entry.SourceRef) is { } path
                ? Results.File(path, "image/jpeg", lastModified: File.GetLastWriteTimeUtc(path))
                : ApiProblems.NotFound("목록 미리보기가 없습니다.");
        })
        .WithName("GetLibraryPreview")
        .Produces(200, contentType: "image/jpeg")
        .ProducesProblem(404);

        app.MapGet("/api/media/{matchRef}/thumbnail", async (string matchRef, string? frame, IMatchRefStore store,
            MediaManifestCatalog catalog, ThumbnailReader reader, TimeProvider clock, CancellationToken ct) =>
        {
            var hit = await GetMatchAsync(matchRef, store, clock, ct).ConfigureAwait(false);
            if (hit is null) return ApiProblems.NotFound("영상이 없거나 만료되었다.");
            if (frame is not (null or "start" or "middle" or "end"))
                return ApiProblems.BadRequest("frame은 start, middle, end 중 하나입니다.");
            var second = frame switch
            {
                "start" => hit.StartSec,
                "end" => Math.Max(hit.StartSec, hit.EndSec - 0.15),
                _ => (hit.StartSec + hit.EndSec) / 2,
            };
            return await reader.ReadAsync(catalog.Find(hit.SourceRef), second, ct).ConfigureAwait(false);
        })
        .WithName("GetMatchThumbnail")
        .ProducesProblem(400)
        .Produces(200, contentType: "image/jpeg")
        .ProducesProblem(404);

        app.MapGet("/api/media/{matchRef}/sources", async (string matchRef, IMatchRefStore store, MediaManifestCatalog catalog, FlightIndex flights, GyroIndex gyro, VisualEvidenceIndex evidence, TimeProvider clock, CancellationToken ct) =>
        {
            var match = await GetMatchAsync(matchRef, store, clock, ct).ConfigureAwait(false);
            var entry = match is null ? null : catalog.Find(match.SourceRef);
            if (entry is null)
            {
                return ApiProblems.NotFound("영상이 없거나 만료되었다.");
            }

            var sources = entry.Playback
                .Select((p, i) => new MediaSource($"/api/media/{matchRef}/{i.ToString(CultureInfo.InvariantCulture)}", p.MimeType))
                .ToList();
            return Results.Ok(new MediaSources(entry.DurationSec, sources, match!.Index.Backend == "motion" ? null : flights.Points(entry.SourceRef, match.StartSec, match.EndSec),
                gyro.Find(entry.SourceRef, match.StartSec, match.EndSec),
                evidence.Find(entry.SourceRef, match.StartSec, match.EndSec)));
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

    internal static HashSet<string>? SelectedSources(string[]? ids, MediaManifestCatalog catalog)
    {
        if (ids is null) return null;
        var selected = ids.ToHashSet(StringComparer.Ordinal);
        var sources = catalog.Items.Where(e => selected.Contains(LibraryId(e.SourceRef)))
            .Select(e => e.SourceRef).ToHashSet(StringComparer.Ordinal);
        return sources.Count == ids.Length ? sources : [];
    }

    private static string LibraryId(string sourceRef) =>
        Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(sourceRef)))[..16];

    private static async Task<MediaEntry?> FindAsync(
        string matchRef, IMatchRefStore store, MediaManifestCatalog catalog, TimeProvider clock, CancellationToken ct)
    {
        var hit = await GetMatchAsync(matchRef, store, clock, ct).ConfigureAwait(false);
        return hit is null ? null : catalog.Find(hit.SourceRef);
    }

    private static async Task<MatchRefRecord?> GetMatchAsync(
        string matchRef, IMatchRefStore store, TimeProvider clock, CancellationToken ct)
    {
        if (!MatchRefs.IsWellFormed(matchRef))
        {
            return null;
        }

        var record = await store.GetAsync(matchRef, ct).ConfigureAwait(false);
        return record is null || record.ExpiresAt <= clock.GetUtcNow() ? null : record;
    }
}

/// <param name="Id">sourceRef의 SHA-256 앞 16자리. manifest 순서와 무관하게 유지되며 경로를 드러내지 않는다.</param>
internal sealed record LibraryVideo(string Id, string Title, double DurationSec, bool HasFlightData, bool HasMotionData, string? FlightSourceFormat, bool HasGyroData);
