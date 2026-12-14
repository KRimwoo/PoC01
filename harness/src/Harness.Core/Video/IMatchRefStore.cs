namespace Harness.Core.Video;

public interface IMatchRefStore
{
    Task SaveAsync(IReadOnlyList<MatchRefRecord> records, CancellationToken ct);

    Task<MatchRefRecord?> GetAsync(string matchRef, CancellationToken ct);
}

public sealed record MatchRefRecord(
    string MatchRef,
    string GenerationId,
    string SessionId,
    string SourceRef,
    double StartSec,
    double EndSec,
    double Score,
    VideoIndexInfo Index,
    DateTimeOffset ExpiresAt);
