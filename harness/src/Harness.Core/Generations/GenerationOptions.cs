namespace Harness.Core.Generations;

public sealed class GenerationOptions
{
    public const string SectionName = "Generation";

    /// <summary>의도 추론에 전달하는 locale.</summary>
    public string Locale { get; set; } = "ko-KR";

    /// <summary>사용자 요청 최대 길이 (입력 검증).</summary>
    public int MaxRequestLength { get; set; } = 2000;
}
