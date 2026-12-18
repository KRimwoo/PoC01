using System.Globalization;
using System.Text.Json.Nodes;
using Harness.Core.Generations;
using Harness.Core.Sessions;
using Microsoft.Data.Sqlite;

namespace Harness.Infrastructure.Storage;

public sealed class SqliteGenerationStore(SqliteDatabase database) : IGenerationStore
{
    public async Task CreateSessionAsync(SessionRecord session, CancellationToken ct)
    {
        await ExecuteAsync(
            "INSERT INTO sessions(session_id, created_at, profile) VALUES ($id, $at, $profile)",
            ct,
            ("$id", session.SessionId), ("$at", Format(session.CreatedAt)), ("$profile", session.Profile)).ConfigureAwait(false);
    }

    public async Task<SessionRecord?> GetSessionAsync(string sessionId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(connection, "SELECT session_id, created_at, profile FROM sessions WHERE session_id = $id", ("$id", sessionId));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        return await reader.ReadAsync(ct).ConfigureAwait(false)
            ? new SessionRecord(reader.GetString(0), Parse(reader.GetString(1)), reader.GetString(2))
            : null;
    }

    public async Task CreateGenerationAsync(GenerationRecord generation, CancellationToken ct)
    {
        await ExecuteAsync(
            """
            INSERT INTO generations(generation_id, session_id, state, request_text, renderer_capabilities, started_at)
            VALUES ($id, $session, $state, $text, $caps, $at)
            """,
            ct,
            ("$id", generation.GenerationId), ("$session", generation.SessionId), ("$state", StateName(generation.State)),
            ("$text", generation.RequestText), ("$caps", generation.RendererCapabilities.ToJsonString()), ("$at", Format(generation.StartedAt))).ConfigureAwait(false);
    }

    public async Task<GenerationRecord?> GetGenerationAsync(string generationId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(
            connection,
            "SELECT generation_id, session_id, state, request_text, renderer_capabilities, started_at, ended_at, error_code FROM generations WHERE generation_id = $id",
            ("$id", generationId));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        if (!await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            return null;
        }

        return new GenerationRecord(
            reader.GetString(0),
            reader.GetString(1),
            Enum.Parse<GenerationState>(reader.GetString(2), ignoreCase: true),
            reader.GetString(3),
            JsonNode.Parse(reader.GetString(4))!.AsObject(),
            Parse(reader.GetString(5)),
            reader.IsDBNull(6) ? null : Parse(reader.GetString(6)),
            reader.IsDBNull(7) ? null : reader.GetString(7));
    }

    public async Task UpdateGenerationStateAsync(string generationId, GenerationState state, string? errorCode, CancellationToken ct)
    {
        var endedAt = GenerationStates.IsTerminal(state) ? Format(DateTimeOffset.UtcNow) : null;
        await ExecuteAsync(
            "UPDATE generations SET state = $state, error_code = COALESCE($code, error_code), ended_at = COALESCE($ended, ended_at) WHERE generation_id = $id",
            ct,
            ("$id", generationId), ("$state", StateName(state)), ("$code", errorCode), ("$ended", endedAt)).ConfigureAwait(false);
    }

    public Task SetGenerationIntentAsync(string generationId, JsonObject intent, CancellationToken ct) =>
        ExecuteAsync("UPDATE generations SET intent = $v WHERE generation_id = $id", ct, ("$id", generationId), ("$v", intent.ToJsonString()));

    public Task SetGenerationDiagnosticsAsync(string generationId, JsonObject diagnostics, CancellationToken ct) =>
        ExecuteAsync("UPDATE generations SET diagnostics = $v WHERE generation_id = $id", ct, ("$id", generationId), ("$v", diagnostics.ToJsonString()));

    public async Task<JsonObject?> GetGenerationDiagnosticsAsync(string generationId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(connection, "SELECT intent, diagnostics FROM generations WHERE generation_id = $id", ("$id", generationId));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        if (!await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            return null;
        }

        return new JsonObject
        {
            ["intent"] = reader.IsDBNull(0) ? null : JsonNode.Parse(reader.GetString(0)),
            ["diagnostics"] = reader.IsDBNull(1) ? null : JsonNode.Parse(reader.GetString(1)),
        };
    }

    public Task AppendEventAsync(GenerationEvent generationEvent, CancellationToken ct) =>
        ExecuteAsync(
            "INSERT INTO events(generation_id, seq, type, payload, created_at) VALUES ($id, $seq, $type, $payload, $at)",
            ct,
            ("$id", generationEvent.GenerationId), ("$seq", generationEvent.Seq), ("$type", generationEvent.Type),
            ("$payload", generationEvent.Data.ToJsonString()), ("$at", Format(generationEvent.CreatedAt)));

    public async Task<IReadOnlyList<GenerationEvent>> GetEventsAsync(string generationId, long afterSeq, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(
            connection,
            "SELECT seq, type, payload, created_at FROM events WHERE generation_id = $id AND seq > $after ORDER BY seq",
            ("$id", generationId), ("$after", afterSeq));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var events = new List<GenerationEvent>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            events.Add(new GenerationEvent(
                generationId, reader.GetInt64(0), reader.GetString(1), JsonNode.Parse(reader.GetString(2))!.AsObject(), Parse(reader.GetString(3))));
        }

        return events;
    }

    public async Task<SurfaceSnapshot?> PreviousResultAsync(string sessionId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(connection,
            """
            SELECT generation_id FROM generations
            WHERE session_id = $s AND state = 'completed'
            ORDER BY ended_at DESC, rowid DESC LIMIT 1
            """, ("$s", sessionId));
        var id = await command.ExecuteScalarAsync(ct).ConfigureAwait(false) as string;
        return id is null ? null : await GetSurfaceAsync(sessionId, "result-" + id, ct).ConfigureAwait(false);
    }

    public async Task<SurfaceSnapshot?> GetSurfaceAsync(string sessionId, string surfaceId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(
            connection,
            "SELECT generation_id, revision, messages FROM surface_snapshots WHERE session_id = $s AND surface_id = $id",
            ("$s", sessionId), ("$id", surfaceId));
        await using var reader = await command.ExecuteReaderAsync(ct).ConfigureAwait(false);
        return await reader.ReadAsync(ct).ConfigureAwait(false)
            ? new SurfaceSnapshot(sessionId, surfaceId, reader.GetString(0), reader.GetInt32(1), JsonNode.Parse(reader.GetString(2))!.AsArray())
            : null;
    }

    public Task SaveSurfaceAsync(SurfaceSnapshot snapshot, CancellationToken ct) =>
        ExecuteAsync(
            """
            INSERT INTO surface_snapshots(session_id, surface_id, generation_id, revision, messages)
            VALUES ($s, $id, $g, $r, $m)
            ON CONFLICT(session_id, surface_id) DO UPDATE SET generation_id = $g, revision = $r, messages = $m
            """,
            ct,
            ("$s", snapshot.SessionId), ("$id", snapshot.SurfaceId), ("$g", snapshot.GenerationId), ("$r", snapshot.Revision),
            ("$m", snapshot.Messages.ToJsonString()));

    internal static string Format(DateTimeOffset value) => value.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);

    internal static DateTimeOffset Parse(string value) => DateTimeOffset.Parse(value, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind);

    private static string StateName(GenerationState state) => state.ToString().ToLowerInvariant();

    internal static SqliteCommand Command(SqliteConnection connection, string sql, params (string Name, object? Value)[] parameters)
    {
        var command = connection.CreateCommand();
#pragma warning disable CA2100 // SQL 문자열은 이 클래스의 상수뿐이며 값은 모두 매개변수로 바인딩한다.
        command.CommandText = sql;
#pragma warning restore CA2100
        foreach (var (name, value) in parameters)
        {
            command.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return command;
    }

    private async Task ExecuteAsync(string sql, CancellationToken ct, params (string Name, object? Value)[] parameters)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var command = Command(connection, sql, parameters);
        await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }
}
