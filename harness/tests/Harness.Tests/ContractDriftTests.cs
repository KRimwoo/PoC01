using System.Text.Json;
using System.Text.Json.Nodes;
using Harness.Tests.Support;

namespace Harness.Tests;

/// <summary>
/// Renderer ↔ Harness 계약 드리프트 검사 (CLAUDE.md §2.4). 계약 원천: contracts/harness.openapi.json.
/// 갱신: scripts/export-contracts.sh (HARNESS_UPDATE_CONTRACT=1로 이 테스트를 실행).
/// </summary>
public sealed class ContractDriftTests
{
    private static readonly JsonSerializerOptions Indented = new() { WriteIndented = true };

    [Fact]
    public async Task Openapi_document_matches_committed_contract()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var document = JsonNode.Parse(await client.GetStringAsync(new Uri("/openapi/v1.json", UriKind.Relative)))!;
        var rendered = Normalize(document)!.ToJsonString(Indented) + "\n";
        var path = Path.Combine(RepoRoot(), "contracts", "harness.openapi.json");

        if (Environment.GetEnvironmentVariable("HARNESS_UPDATE_CONTRACT") == "1")
        {
            await File.WriteAllTextAsync(path, rendered);
            return;
        }

        Assert.True(File.Exists(path), $"계약 파일이 없다: {path} (scripts/export-contracts.sh 실행)");
        Assert.Equal(await File.ReadAllTextAsync(path), rendered);
    }

    /// <summary>키 순서를 정렬하고 실행 환경에 따라 달라지는 servers 항목을 뺀다.</summary>
    private static JsonNode? Normalize(JsonNode? node)
    {
        switch (node)
        {
            case JsonObject obj:
                var sorted = new JsonObject();
                foreach (var (key, value) in obj.OrderBy(p => p.Key, StringComparer.Ordinal))
                {
                    if (key != "servers")
                    {
                        sorted[key] = Normalize(value?.DeepClone());
                    }
                }

                return sorted;
            case JsonArray array:
                return new JsonArray([.. array.Select(item => Normalize(item?.DeepClone()))]);
            default:
                return node?.DeepClone();
        }
    }

    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "contracts")))
        {
            dir = dir.Parent;
        }

        return dir?.FullName ?? throw new InvalidOperationException("저장소 루트(contracts/)를 찾을 수 없다.");
    }
}
