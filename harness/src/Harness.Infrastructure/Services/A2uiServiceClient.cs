using System.Text.Json.Nodes;
using Harness.Core.Services;

namespace Harness.Infrastructure.Services;

/// <summary>a2ui-service HTTP 클라이언트 (contracts/a2ui-service.openapi.json).</summary>
public sealed class A2uiServiceClient(HttpClient client) : IUiService
{
    private const string Service = "a2ui-service";

    public async Task<IntentResult> InferIntentAsync(IntentRequest request, string? scenario, CancellationToken ct)
    {
        var body = new IntentRequestDto(request.Text, [.. request.AllowedWorkflows], request.Locale);
        var response = await ServiceHttp.SendAsync<IntentResponseDto>(client, Service, HttpMethod.Post, "v1/intent", body, scenario, ct).ConfigureAwait(false);
        return new IntentResult(new Intent(response.Intent.Workflow, response.Intent.Query, response.Intent.TopK, response.Intent.Scene, response.Intent.Route), response.Diagnostics);
    }

    public async Task<JsonArray> BuildProgressAsync(ProgressRequest request, CancellationToken ct)
    {
        var body = new ProgressRequestDto(request.SurfaceId, request.Stage, request.Message, request.RendererCapabilities, request.PriorMessages);
        var response = await ServiceHttp.SendAsync<MessagesResponseDto>(client, Service, HttpMethod.Post, "v1/surfaces/progress", body, null, ct).ConfigureAwait(false);
        return ServiceHttp.RequireObjectArray(response.Messages, Service, "messages");
    }

    public async Task<ComposeResult> ComposeAsync(ComposeRequest request, string? scenario, CancellationToken ct)
    {
        var body = new ComposeRequestDto(
            request.SurfaceId, request.Task, request.Query, request.Results, request.PriorMessages, request.RendererCapabilities,
            new ComposeOptionsDto(request.Options.Format, request.Options.MaxAttempts, request.Options.Strategy, request.Options.RequestText));
        var response = await ServiceHttp.SendAsync<ComposeResponseDto>(client, Service, HttpMethod.Post, "v1/surfaces/compose", body, scenario, ct).ConfigureAwait(false);
        return new ComposeResult(ServiceHttp.RequireObjectArray(response.Messages, Service, "messages"), response.Diagnostics, response.FallbackUsed);
    }

    private sealed record IntentRequestDto(string Text, string[] AllowedWorkflows, string Locale);

    private sealed record IntentDto(string Workflow, string Query, int TopK, string? Scene = null, string? Route = null);

    private sealed record IntentResponseDto(IntentDto Intent, JsonObject Diagnostics);

    private sealed record ProgressRequestDto(string SurfaceId, string Stage, string Message, JsonObject RendererCapabilities, JsonArray PriorMessages);

    private sealed record MessagesResponseDto(JsonArray Messages);

    private sealed record ComposeOptionsDto(string Format, int MaxAttempts, string Strategy,
        [property: System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
        string? RequestText);

    private sealed record ComposeRequestDto(
        string SurfaceId, string Task, string Query, JsonArray Results, JsonArray PriorMessages, JsonObject RendererCapabilities, ComposeOptionsDto Options);

    private sealed record ComposeResponseDto(JsonArray Messages, JsonObject Diagnostics, bool FallbackUsed);
}
