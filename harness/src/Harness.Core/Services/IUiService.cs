using System.Text.Json.Nodes;

namespace Harness.Core.Services;

/// <summary>a2ui-service 경계 (CONTRACTS §2). 업무 중립이며 결과 항목은 업무가 정한 JSON으로 전달한다.</summary>
public interface IUiService
{
    Task<IntentResult> InferIntentAsync(IntentRequest request, string? scenario, CancellationToken ct);

    Task<JsonArray> BuildProgressAsync(ProgressRequest request, CancellationToken ct);

    Task<ComposeResult> ComposeAsync(ComposeRequest request, string? scenario, CancellationToken ct);
}

public sealed record IntentRequest(string Text, IReadOnlyList<string> AllowedWorkflows, string Locale);

public sealed record Intent(string Workflow, string Query, int TopK, string? Scene = null, string? Route = null);

public sealed record IntentResult(Intent Intent, JsonObject Diagnostics);

public sealed record ProgressRequest(
    string SurfaceId, string Stage, string Message, JsonObject RendererCapabilities, JsonArray PriorMessages);

public sealed record ComposeOptions(string Format, int MaxAttempts, string Strategy, string? RequestText = null);

public sealed record ComposeRequest(
    string SurfaceId,
    string Task,
    string Query,
    JsonArray Results,
    JsonArray PriorMessages,
    JsonObject RendererCapabilities,
    ComposeOptions Options);

public sealed record ComposeResult(JsonArray Messages, JsonObject Diagnostics, bool FallbackUsed);

public enum ServiceFailureKind
{
    Unavailable,
    Timeout,
    ErrorResponse,
    InvalidResponse,
}

/// <summary>서비스 호출 실패. 응답 스키마 위반도 여기에 포함된다(InvalidResponse).</summary>
public sealed class ServiceCallException(string service, ServiceFailureKind kind, string message, int? status = null, string? code = null, Exception? inner = null)
    : Exception(message, inner)
{
    public string Service { get; } = service;

    public ServiceFailureKind Kind { get; } = kind;

    public int? Status { get; } = status;

    public string? Code { get; } = code;
}
