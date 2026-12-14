namespace Harness.Core.Generations;

/// <summary>
/// 서비스 시나리오 헤더(X-Mock-Scenario) 전달값. mock 프로파일에서만 허용한다(Api 계층에서 검사).
/// Harness는 시나리오를 해석하지 않고 그대로 전달한다.
/// </summary>
public sealed record ServiceScenarios(string? Search, string? Llm)
{
    public static readonly ServiceScenarios None = new(null, null);
}
