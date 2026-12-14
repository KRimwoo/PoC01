using System.Text.Json.Nodes;
using Harness.Core.Video;
using Harness.Infrastructure.Storage;

namespace Harness.Infrastructure.Video;

public sealed class SqliteMatchRefStore(SqliteDatabase database) : IMatchRefStore
{
    public async Task SaveAsync(IReadOnlyList<MatchRefRecord> records, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var transaction = (Microsoft.Data.Sqlite.SqliteTransaction)await connection.BeginTransactionAsync(ct).ConfigureAwait(false);
        foreach (var r in records)
        {
            await using var command = SqliteGenerationStore.Command(
                connection,
                """
                INSERT INTO match_refs(match_ref, generation_id, session_id, source_ref, start_sec, end_sec, score, index_info, expires_at)
                VALUES ($ref, $g, $s, $src, $start, $end, $score, $index, $exp)
                """,
                ("$ref", r.MatchRef), ("$g", r.GenerationId), ("$s", r.SessionId), ("$src", r.SourceRef), ("$start", r.StartSec),
                ("$end", r.EndSec), ("$score", r.Score), ("$index", IndexJson(r.Index)), ("$exp", SqliteGenerationStore.Format(r.ExpiresAt)));
            command.Transaction = transaction;
            await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
        }

        await transaction.CommitAsync(ct).ConfigureAwait(false);
    }

    public async Task<MatchRefRecord?> GetAsync(string matchRef, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = SqliteGenerationStore.Command(
            connection,
            "SELECT generation_id, session_id, source_ref, start_sec, end_sec, score, index_info, expires_at FROM match_refs WHERE match_ref = $ref",
            ("$ref", matchRef));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        if (!await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            return null;
        }

        var index = JsonNode.Parse(reader.GetString(6))!.AsObject();
        return new MatchRefRecord(
            matchRef,
            reader.GetString(0),
            reader.GetString(1),
            reader.GetString(2),
            reader.GetDouble(3),
            reader.GetDouble(4),
            reader.GetDouble(5),
            new VideoIndexInfo((string)index["backend"]!, (string)index["model"]!, (string)index["collection"]!),
            SqliteGenerationStore.Parse(reader.GetString(7)));
    }

    private static string IndexJson(VideoIndexInfo index) =>
        new JsonObject { ["backend"] = index.Backend, ["model"] = index.Model, ["collection"] = index.Collection }.ToJsonString();
}
