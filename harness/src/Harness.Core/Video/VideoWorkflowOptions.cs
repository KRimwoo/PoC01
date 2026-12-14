namespace Harness.Core.Video;

public sealed class VideoWorkflowOptions
{
    public const string SectionName = "VideoWorkflow";

    /// <summary>LLM 결과 화면 생성 최대 시도 횟수 (Baseline 단순 재시도, BENCHMARK).</summary>
    public int MaxComposeAttempts { get; set; } = 2;

    /// <summary>matchRef 유효 시간.</summary>
    public TimeSpan MatchRefTtl { get; set; } = TimeSpan.FromHours(12);
}
