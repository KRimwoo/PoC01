using System.Text.Json.Nodes;

namespace Harness.Core.Generations;

public sealed record GenerationRecord(
    string GenerationId,
    string SessionId,
    GenerationState State,
    string RequestText,
    JsonObject RendererCapabilities,
    DateTimeOffset StartedAt,
    DateTimeOffset? EndedAt,
    string? ErrorCode)
{
    public IReadOnlySet<string>? Sources { get; init; }
}
