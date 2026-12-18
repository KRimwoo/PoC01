using System.Text.Json.Nodes;
using Harness.Api.Startup;
using Harness.Core.Generations;
using Harness.Core.Workflows;
using Harness.Infrastructure.Storage;
using Microsoft.Extensions.Options;

namespace Harness.Api.Endpoints;

internal static class GenerationEndpoints
{
    private const int MaxScenarioLength = 64;

    public static void Map(WebApplication app)
    {
        app.MapPost("/api/generations", async (
            CreateGenerationRequest request,
            IGenerationStore store,
            GenerationPipeline pipeline,
            Harness.Infrastructure.Video.MediaManifestCatalog catalog,
            IOptions<HarnessOptions> harness,
            IOptions<GenerationOptions> generationOptions,
            CancellationToken ct) =>
        {
            var session = await store.GetSessionAsync(request.SessionId, ct).ConfigureAwait(false);
            if (session is null)
            {
                return ApiProblems.NotFound("세션이 없다.");
            }

            var text = request.Text.Trim();
            if (text.Length == 0 || text.Length > generationOptions.Value.MaxRequestLength)
            {
                return ApiProblems.BadRequest($"요청은 1~{generationOptions.Value.MaxRequestLength}자여야 한다.");
            }

            var capabilityError = RendererCapabilities.Validate(request.RendererCapabilities);
            if (capabilityError is not null)
            {
                return ApiProblems.BadRequest(capabilityError);
            }

            var scenarios = ToScenarios(request.Scenarios, harness.Value.Profile!, out var scenarioError);
            if (scenarioError is not null)
            {
                return ApiProblems.BadRequest(scenarioError);
            }

            var sources = MediaEndpoints.SelectedSources(request.VideoIds, catalog);
            if (sources is { Count: 0 })
                return ApiProblems.BadRequest("검색 대상 영상을 한 개 이상 선택하세요. 목록이 변경되면 새로고침하세요.");

            var generation = await pipeline.StartAsync(session, text, request.RendererCapabilities, scenarios, ct, sources).ConfigureAwait(false);
            return Results.Accepted(
                $"/api/generations/{generation.GenerationId}",
                new GenerationAccepted(generation.GenerationId, EventsUrl(generation.GenerationId)));
        })
        .WithName("CreateGeneration")
        .Produces<GenerationAccepted>(StatusCodes.Status202Accepted)
        .ProducesProblem(StatusCodes.Status400BadRequest)
        .ProducesProblem(StatusCodes.Status404NotFound);

        app.MapGet("/api/generations/{generationId}/events", SseEndpoint.StreamAsync)
            .WithName("StreamGenerationEvents")
            .Produces(StatusCodes.Status200OK, contentType: "text/event-stream")
            .ProducesProblem(StatusCodes.Status404NotFound);

        app.MapPost("/api/generations/{generationId}/cancel", async (string generationId, IGenerationStore store, GenerationPipeline pipeline, CancellationToken ct) =>
        {
            var generation = await store.GetGenerationAsync(generationId, ct).ConfigureAwait(false);
            if (generation is null)
            {
                return ApiProblems.NotFound("Generation이 없다.");
            }

            return pipeline.Cancel(generationId)
                ? Results.Accepted()
                : ApiProblems.Create(StatusCodes.Status409Conflict, "ALREADY_FINISHED", "이미 종료된 Generation이다.");
        })
        .WithName("CancelGeneration")
        .Produces(StatusCodes.Status202Accepted)
        .ProducesProblem(StatusCodes.Status404NotFound)
        .ProducesProblem(StatusCodes.Status409Conflict);

        app.MapGet("/api/debug/generations/{generationId}", async (string generationId, IGenerationStore store, SqliteGenerationStore sqlite, IOptions<HarnessOptions> harness, CancellationToken ct) =>
        {
            if (!harness.Value.EnableDebugEndpoints)
            {
                return ApiProblems.NotFound("debug API가 비활성화되어 있다.");
            }

            var generation = await store.GetGenerationAsync(generationId, ct).ConfigureAwait(false);
            if (generation is null)
            {
                return ApiProblems.NotFound("Generation이 없다.");
            }

            var events = await store.GetEventsAsync(generationId, 0, ct).ConfigureAwait(false);
            var details = await sqlite.GetGenerationDiagnosticsAsync(generationId, ct).ConfigureAwait(false);
            var body = new JsonObject
            {
                ["generationId"] = generation.GenerationId,
                ["state"] = GenerationPipeline.StateName(generation.State),
                ["errorCode"] = generation.ErrorCode,
                ["intent"] = details?["intent"]?.DeepClone(),
                ["diagnostics"] = details?["diagnostics"]?.DeepClone(),
                ["events"] = new JsonArray([.. events.Select(e => (JsonNode)new JsonObject
                {
                    ["id"] = e.EventId,
                    ["type"] = e.Type,
                    ["data"] = e.Data.DeepClone(),
                })]),
            };
            return Results.Text(body.ToJsonString(), "application/json");
        })
        .WithName("DebugGeneration")
        .Produces<JsonObject>()
        .ProducesProblem(StatusCodes.Status404NotFound);
    }

    public static string EventsUrl(string generationId) => $"/api/generations/{generationId}/events";

    private static ServiceScenarios ToScenarios(GenerationScenarios? requested, string profile, out string? error)
    {
        error = null;
        if (requested is null || (requested.Search is null && requested.Llm is null))
        {
            return ServiceScenarios.None;
        }

        if (profile != "mock")
        {
            error = "scenarios는 mock 프로파일에서만 허용된다.";
            return ServiceScenarios.None;
        }

        if (requested.Search?.Length > MaxScenarioLength || requested.Llm?.Length > MaxScenarioLength)
        {
            error = "scenario 값이 너무 길다.";
            return ServiceScenarios.None;
        }

        return new ServiceScenarios(requested.Search, requested.Llm);
    }
}

internal static class RendererCapabilities
{
    /// <summary>A2UI v1.0 renderer capabilities 형식 검사. catalog 협상 자체는 a2ui-service(SDK)가 한다.</summary>
    public static string? Validate(JsonObject capabilities)
    {
        if (capabilities["1.0"] is not JsonObject v1 || v1["supportedCatalogIds"] is not JsonArray ids)
        {
            return "rendererCapabilities[\"1.0\"].supportedCatalogIds가 필요하다.";
        }

        if (ids.Count is 0 or > 20 || ids.Any(id => id is not JsonValue value || !value.TryGetValue<string>(out var s) || s.Length is 0 or > 300))
        {
            return "supportedCatalogIds는 1~20개의 문자열이어야 한다.";
        }

        return capabilities.ToJsonString().Length > 64 * 1024 ? "rendererCapabilities가 너무 크다." : null;
    }
}
