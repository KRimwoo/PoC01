namespace Harness.Core.Sessions;

public sealed record SessionRecord(string SessionId, DateTimeOffset CreatedAt, string Profile);
