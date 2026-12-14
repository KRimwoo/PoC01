using System.Text.Json.Nodes;

namespace Harness.Core.Profiles;

/// <summary>
/// 실행 프로파일 정책 (CLAUDE.md §3, ARCHITECTURE §10.4). 서비스 /v1/info를 보고 위반 목록을 돌려준다.
/// 위반이 하나라도 있으면 Harness는 기동하지 않는다(묵시적 Mock 대체 금지).
/// </summary>
public static class ProfilePolicy
{
    public static readonly IReadOnlyList<string> Profiles = ["mock", "local-ai", "gpu"];
    public static readonly IReadOnlyList<string> EgressPolicies = ["local-only", "allowlist", "public"];

    public static IReadOnlyList<string> Check(string profile, string expectedEgressPolicy, JsonObject a2uiInfo, JsonObject searchInfo)
    {
        var violations = new List<string>();
        if (!Profiles.Contains(profile))
        {
            violations.Add($"알 수 없는 프로파일: {profile}");
            return violations;
        }

        if (!EgressPolicies.Contains(expectedEgressPolicy))
        {
            violations.Add($"알 수 없는 AI egress 정책: {expectedEgressPolicy}");
        }

        var llmProvider = (string?)a2uiInfo["llm"]?["provider"];
        var searchProvider = (string?)searchInfo["provider"];
        if (llmProvider is null || searchProvider is null)
        {
            violations.Add("서비스 /v1/info에 provider 정보가 없다.");
            return violations;
        }

        if (profile != "mock" && searchProvider == "mock")
        {
            violations.Add($"{profile} 프로파일에서 sentrysearch-service가 mock provider로 실행 중이다.");
        }

        if (profile == "gpu" && llmProvider == "mock")
        {
            violations.Add("gpu 프로파일에서 a2ui-service가 mock LLM으로 실행 중이다.");
        }

        foreach (var (name, info) in new[] { ("a2ui-service", a2uiInfo), ("sentrysearch-service", searchInfo) })
        {
            var reported = (string?)info["egressPolicy"];
            if (reported != expectedEgressPolicy)
            {
                violations.Add($"{name}의 egress 정책({reported ?? "없음"})이 Harness 설정({expectedEgressPolicy})과 다르다.");
            }
        }

        return violations;
    }
}
