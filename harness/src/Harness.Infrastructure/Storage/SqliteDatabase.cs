using Microsoft.Data.Sqlite;

namespace Harness.Infrastructure.Storage;

/// <summary>SQLite 연결과 스키마 (CONTRACTS §6). Harness만 소유한다.</summary>
public sealed class SqliteDatabase
{
    private const string Schema = """
        PRAGMA journal_mode = WAL;
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS generations (
            generation_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES sessions(session_id),
            state TEXT NOT NULL,
            request_text TEXT NOT NULL,
            renderer_capabilities TEXT NOT NULL,
            intent TEXT NULL,
            diagnostics TEXT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT NULL,
            error_code TEXT NULL);
        CREATE TABLE IF NOT EXISTS events (
            generation_id TEXT NOT NULL REFERENCES generations(generation_id),
            seq INTEGER NOT NULL,
            type TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (generation_id, seq));
        CREATE TABLE IF NOT EXISTS surface_snapshots (
            session_id TEXT NOT NULL,
            surface_id TEXT NOT NULL,
            generation_id TEXT NOT NULL,
            revision INTEGER NOT NULL,
            messages TEXT NOT NULL,
            PRIMARY KEY (session_id, surface_id));
        CREATE TABLE IF NOT EXISTS match_refs (
            match_ref TEXT PRIMARY KEY,
            generation_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            source_ref TEXT NOT NULL,
            start_sec REAL NOT NULL,
            end_sec REAL NOT NULL,
            score REAL NOT NULL,
            index_info TEXT NOT NULL,
            expires_at TEXT NOT NULL);
        """;

    private readonly string _connectionString;

    public SqliteDatabase(string databasePath)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(databasePath);
        var directory = Path.GetDirectoryName(Path.GetFullPath(databasePath));
        if (directory is not null)
        {
            Directory.CreateDirectory(directory);
        }

        _connectionString = new SqliteConnectionStringBuilder
        {
            DataSource = databasePath,
            Mode = SqliteOpenMode.ReadWriteCreate,
            Pooling = true,
            ForeignKeys = true,
        }.ToString();

        using var connection = new SqliteConnection(_connectionString);
        connection.Open();
        using var command = connection.CreateCommand();
        command.CommandText = Schema;
        command.ExecuteNonQuery();
    }

    public async Task<SqliteConnection> OpenAsync(CancellationToken ct)
    {
        var connection = new SqliteConnection(_connectionString);
        await connection.OpenAsync(ct).ConfigureAwait(false);
        return connection;
    }
}
