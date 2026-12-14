using Harness.Core.Video;
using Harness.Infrastructure.Video;

namespace Harness.Api.Endpoints;

/// <summary>matchRef → 영상 바이트 (HTTP Range). sourceRef·파일 경로는 응답에 노출하지 않는다 (ARCHITECTURE §9).</summary>
internal static class MediaEndpoints
{
    public static void Map(WebApplication app)
    {
        app.MapGet("/api/media/{matchRef}", async (string matchRef, IMatchRefStore store, VideoFileResolver resolver, TimeProvider clock, CancellationToken ct) =>
        {
            if (!MatchRefs.IsWellFormed(matchRef))
            {
                return ApiProblems.NotFound("영상이 없다.");
            }

            var record = await store.GetAsync(matchRef, ct).ConfigureAwait(false);
            if (record is null || record.ExpiresAt <= clock.GetUtcNow())
            {
                return ApiProblems.NotFound("영상이 없거나 만료되었다.");
            }

            var video = resolver.Resolve(record.SourceRef);
            return video is null
                ? ApiProblems.NotFound("영상 파일을 찾을 수 없다.")
                : Results.File(video.FullPath, video.ContentType, enableRangeProcessing: true);
        })
        .WithName("GetMedia")
        .Produces(StatusCodes.Status200OK, contentType: "video/webm")
        .Produces(StatusCodes.Status206PartialContent, contentType: "video/webm")
        .ProducesProblem(StatusCodes.Status404NotFound);
    }
}
