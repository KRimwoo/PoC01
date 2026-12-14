using System.Security.Cryptography;

namespace Harness.Core.Generations;

/// <summary>식별자 발급. 시간 순 정렬이 가능한 UUIDv7을 쓴다.</summary>
public static class Ids
{
    public static string NewSessionId() => "ses_" + Guid.CreateVersion7().ToString("N");

    public static string NewGenerationId() => "gen_" + Guid.CreateVersion7().ToString("N");

    /// <summary>추측할 수 없는 128bit 난수 토큰 (hex 32자).</summary>
    public static string NewRandomToken() => Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(16));
}
