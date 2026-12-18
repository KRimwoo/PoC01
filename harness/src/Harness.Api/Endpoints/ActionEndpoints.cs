using Harness.Api.Startup;
using Harness.Core.Actions;
using Harness.Core.Generations;
using Harness.Core.Workflows;
using Microsoft.Extensions.Options;

namespace Harness.Api.Endpoints;

internal static class ActionEndpoints
{
    public static void Map(WebApplication app)
    {
        app.MapPost("/api/actions", async (
            ActionRequest request,
            IGenerationStore store,
            GenerationPipeline pipeline,
            Harness.Infrastructure.Video.MediaManifestCatalog catalog,
            IEnumerable<IActionHandler> handlers,
            CancellationToken ct) =>
        {
            var session = await store.GetSessionAsync(request.SessionId, ct).ConfigureAwait(false);
            if (session is null)
            {
                return ApiProblems.NotFound("세션이 없다.");
            }

            if (request.Action.SurfaceId != request.SurfaceId)
            {
                return ApiProblems.BadRequest("action.surfaceId가 surfaceId와 다르다.");
            }

            // 세션이 받은 Surface에서 온 Action만 허용한다.
            var surface = await store.GetSurfaceAsync(session.SessionId, request.SurfaceId, ct).ConfigureAwait(false);
            if (surface is null)
            {
                return ApiProblems.NotFound("이 세션의 Surface가 아니다.");
            }

            var handler = handlers.FirstOrDefault(h => h.Name == request.Action.Name);
            if (handler is null)
            {
                return ApiProblems.BadRequest($"허용되지 않은 action: {request.Action.Name}");
            }

            var decision = handler.Decide(request.Action.Context);
            if (!decision.Accepted)
            {
                return ApiProblems.BadRequest(decision.Error ?? "action context가 잘못되었다.");
            }

            if (decision.NewRequestText is null)
            {
                return Results.Accepted(value: new ActionAccepted(null, null));
            }

            var origin = await store.GetGenerationAsync(surface.GenerationId, ct).ConfigureAwait(false);
            if (origin is null)
            {
                return ApiProblems.NotFound("Surface를 만든 Generation이 없다.");
            }

            var sources = MediaEndpoints.SelectedSources(request.VideoIds, catalog);
            if (sources is { Count: 0 })
                return ApiProblems.BadRequest("검색 대상 영상을 한 개 이상 선택하세요. 목록이 변경되면 새로고침하세요.");

            var generation = await pipeline.StartAsync(
                session, decision.NewRequestText, origin.RendererCapabilities, ServiceScenarios.None, ct, sources).ConfigureAwait(false);
            return Results.Accepted(
                $"/api/generations/{generation.GenerationId}",
                new ActionAccepted(generation.GenerationId, GenerationEndpoints.EventsUrl(generation.GenerationId)));
        })
        .WithName("SubmitAction")
        .Produces<ActionAccepted>(StatusCodes.Status202Accepted)
        .ProducesProblem(StatusCodes.Status400BadRequest)
        .ProducesProblem(StatusCodes.Status404NotFound);
    }
}
