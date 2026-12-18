namespace Harness.Core.Video;

public sealed class VideoWorkflowOptions
{
    public const string SectionName = "VideoWorkflow";

    /// <summary>결과 화면 생성 방식으로 허용하는 값. dynamic: 배치 생성, baseline: LLM 생성 후 검증, 실패 시 템플릿. fallback_only: 검증된 템플릿만.</summary>
    public static readonly IReadOnlyList<string> ComposeStrategies = ["baseline", "fallback_only", "dynamic", "adaptive"];

    /// <summary>LLM 결과 화면 생성 최대 시도 횟수 (Baseline 단순 재시도, BENCHMARK).</summary>
    public int MaxComposeAttempts { get; set; } = 2;

    /// <summary>
    /// 결과 화면 생성 방식 (ADR-010). 기본값 없음: 프로파일 설정으로 정한다.
    /// LLM이 제시간에 결과 화면을 만들지 못하는 환경(예: M1 + 4B 모델, 측정값은 ADR-010)은 fallback_only로 둔다.
    /// </summary>
    public string? ComposeStrategy { get; set; }

    /// <summary>UC01 화면 계약 검사(VideoTaskContract) 사용 여부. 기본값 없음: 설정 파일에서 명시한다.</summary>
    public bool? EnableTaskContract { get; set; }

    /// <summary>matchRef 유효 시간.</summary>
    public TimeSpan MatchRefTtl { get; set; } = TimeSpan.FromHours(12);
}
