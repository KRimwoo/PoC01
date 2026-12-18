using System.Text.Json.Nodes;

namespace Harness.Api.Endpoints;

// Renderer ↔ Harness REST 계약 (CONTRACTS §1.1). 필드명은 JSON camelCase.

public sealed record SessionCreated(string SessionId);

public sealed record GenerationScenarios(string? Search = null, string? Llm = null);

public sealed record CreateGenerationRequest(string SessionId, string Text, JsonObject RendererCapabilities, GenerationScenarios? Scenarios = null, string[]? VideoIds = null);

public sealed record GenerationAccepted(string GenerationId, string EventsUrl);

public sealed record RendererAction(string Name, string SurfaceId, string? SourceComponentId = null, string? Timestamp = null, JsonObject? Context = null);

public sealed record ActionRequest(string SessionId, string SurfaceId, RendererAction Action, JsonObject? DataModel = null, string[]? VideoIds = null);

public sealed record ActionAccepted(string? GenerationId, string? EventsUrl);

/// <param name="DurationSec">0초 시작으로 맞춘 시간축 길이. 모든 후보가 같은 시간축이다 (ADR-009).</param>
/// <param name="Sources">브라우저가 순서대로 시도할 재생 후보.</param>
public sealed record MediaSources(double DurationSec, IReadOnlyList<MediaSource> Sources, IReadOnlyList<Harness.Core.Video.FlightPoint>? Flight = null, Harness.Core.Video.GyroSample? Gyro = null, Harness.Infrastructure.Video.VisualEvidence? VisualEvidence = null);

/// <param name="Url">Harness 상대 URL. 파일 경로를 포함하지 않는다.</param>
/// <param name="Type">codecs 매개변수를 포함한 MIME 형식 (HTMLSourceElement.type).</param>
public sealed record MediaSource(string Url, string Type);
