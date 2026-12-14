using System.Text.Json.Nodes;

namespace Harness.Api.Endpoints;

// Renderer ↔ Harness REST 계약 (CONTRACTS §1.1). 필드명은 JSON camelCase.

public sealed record SessionCreated(string SessionId);

public sealed record GenerationScenarios(string? Search = null, string? Llm = null);

public sealed record CreateGenerationRequest(string SessionId, string Text, JsonObject RendererCapabilities, GenerationScenarios? Scenarios = null);

public sealed record GenerationAccepted(string GenerationId, string EventsUrl);

public sealed record RendererAction(string Name, string SurfaceId, string? SourceComponentId = null, string? Timestamp = null, JsonObject? Context = null);

public sealed record ActionRequest(string SessionId, string SurfaceId, RendererAction Action, JsonObject? DataModel = null);

public sealed record ActionAccepted(string? GenerationId, string? EventsUrl);
