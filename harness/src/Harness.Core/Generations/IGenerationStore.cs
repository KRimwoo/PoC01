using System.Text.Json.Nodes;
using Harness.Core.Sessions;

namespace Harness.Core.Generations;

/// <summary>세션·Generation·이벤트·Surface 저장소 (CONTRACTS §6). Harness만 소유한다.</summary>
public interface IGenerationStore
{
    Task CreateSessionAsync(SessionRecord session, CancellationToken ct);

    Task<SessionRecord?> GetSessionAsync(string sessionId, CancellationToken ct);

    Task CreateGenerationAsync(GenerationRecord generation, CancellationToken ct);

    Task<GenerationRecord?> GetGenerationAsync(string generationId, CancellationToken ct);

    Task UpdateGenerationStateAsync(string generationId, GenerationState state, string? errorCode, CancellationToken ct);

    Task SetGenerationIntentAsync(string generationId, JsonObject intent, CancellationToken ct);

    /// <summary>벤치마크·Debug Inspector용 진단 정보 (서비스 diagnostics 원본 포함).</summary>
    Task SetGenerationDiagnosticsAsync(string generationId, JsonObject diagnostics, CancellationToken ct);

    Task AppendEventAsync(GenerationEvent generationEvent, CancellationToken ct);

    Task<IReadOnlyList<GenerationEvent>> GetEventsAsync(string generationId, long afterSeq, CancellationToken ct);

    /// <summary>Surface에 적용된 메시지 누적본. a2ui-service 요청의 priorMessages 원천이다.</summary>
    Task<SurfaceSnapshot?> PreviousResultAsync(string sessionId, CancellationToken ct);

    Task<SurfaceSnapshot?> GetSurfaceAsync(string sessionId, string surfaceId, CancellationToken ct);

    Task SaveSurfaceAsync(SurfaceSnapshot snapshot, CancellationToken ct);
}

public sealed record SurfaceSnapshot(string SessionId, string SurfaceId, string GenerationId, int Revision, JsonArray Messages);
