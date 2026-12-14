using System.Text.Json.Nodes;

namespace Harness.Core.Generations;

/// <summary>SSE로 전송되고 저장소에 기록되는 Generation 이벤트 (CONTRACTS §1.2).</summary>
public sealed record GenerationEvent(string GenerationId, long Seq, string Type, JsonObject Data, DateTimeOffset CreatedAt)
{
    /// <summary>SSE id 필드: {generationId}:{seq}</summary>
    public string EventId => $"{GenerationId}:{Seq}";
}

public static class GenerationEventTypes
{
    public static readonly string Started = "generation.started";
    public static readonly string State = "generation.state";
    public static readonly string A2uiMessages = "a2ui.messages";
    public static readonly string Completed = "generation.completed";
    public static readonly string Failed = "generation.failed";
    public static readonly string Cancelled = "generation.cancelled";

    public static bool IsTerminal(string type) => type == Completed || type == Failed || type == Cancelled;
}
