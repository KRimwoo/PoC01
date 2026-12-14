namespace Harness.Api.Startup;

public sealed class HarnessOptions
{
    public const string SectionName = "Harness";

    /// <summary>mock | local-ai | gpu (기본값 없음).</summary>
    public string? Profile { get; set; }

    /// <summary>서비스가 보고하는 AI_EGRESS_POLICY와 같아야 한다 (기본값 없음).</summary>
    public string? EgressPolicy { get; set; }

    public TimeSpan ServiceReadyTimeout { get; set; } = TimeSpan.FromSeconds(60);

    /// <summary>Debug Inspector API(/api/debug) 노출 여부.</summary>
    public bool EnableDebugEndpoints { get; set; }
}
