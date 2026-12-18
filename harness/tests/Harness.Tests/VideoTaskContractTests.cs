using System.Text.Json.Nodes;
using Harness.Tests.Support;

namespace Harness.Tests;

public sealed class VideoTaskContractTests
{
    private static async Task<List<SseEvent>> SearchAsync(HarnessFactory factory)
    {
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);
        var id = await HarnessApi.StartGenerationAsync(client, session, "해안선");
        return await HarnessApi.ReadEventsAsync(client, id);
    }

    [Fact]
    public async Task Empty_notice_wording_is_not_part_of_the_contract()
    {
        // 화면 계약은 구조만 본다. 안내 문구를 바꾸거나 다른 언어로 써도 거부하지 않는다.
        using var factory = new HarnessFactory();
        factory.Stubs.SearchResults = [];
        factory.Stubs.ChangeSurface = (surface, strategy) =>
            surface["components"]!.AsArray().Single(n => (string)n!["id"]! == "empty")!["text"] = "No results.";

        var events = await SearchAsync(factory);
        var summary = events[^1].Data["summary"]!;
        Assert.False((bool)summary["fallbackUsed"]!);
        Assert.Empty(summary["taskContract"]!["rejected"]!.AsArray());
    }

    [Theory]
    [InlineData("results", "score")]
    [InlineData("results", "title")]
    [InlineData("results", "missing")]
    [InlineData("playback", "selection")]
    [InlineData("playback", "source")]
    [InlineData("surface", "disconnected")]
    [InlineData("refine", "action")]
    [InlineData("empty", "notice")]
    [InlineData("chart", "chart")]
    [InlineData("metrics", "metrics")]
    public async Task Invalid_screen_is_replaced_before_publication(string check, string fault)
    {
        using var factory = new HarnessFactory();
        if (check == "empty")
        {
            factory.Stubs.SearchResults = [];
        }

        factory.Stubs.ChangeSurface = (surface, strategy) =>
        {
            if (strategy != "baseline")
            {
                return;
            }

            var nodes = surface["components"]!;
            var data = surface["dataModel"]!;
            switch (fault)
            {
                case "metrics":
                    nodes.AsArray().Add(JsonNode.Parse("""{"id":"measures","component":"VideoMetrics","items":{"@path":"/results"},"selection":{"@path":"/selection"}}"""));
                    nodes[0]!["children"]!.AsArray().Add("measures");
                    break;
                case "chart":
                    nodes.AsArray().Add(JsonNode.Parse("""{"id":"chart","component":"VideoScoreChart","items":{"@path":"/results"},"selection":{"@path":"/wrong"}}"""));
                    nodes[0]!["children"]!.AsArray().Add("chart");
                    break;
                case "score": data["results"]![0]!["score"] = 0.999; break;
                case "title": data["results"]![0]!["title"] = "오류"; break;
                case "missing": data["results"]!.AsArray().RemoveAt(1); break;
                case "selection": data["selection"]!["startSec"] = 99; break;
                case "source": nodes[5]!["source"]!["@path"] = "/other"; break;
                case "disconnected": nodes[0]!["children"]!.AsArray().RemoveAt(3); break;
                case "action": nodes[2]!["action"]!["event"]!["name"] = "other"; break;
                case "notice":
                    // 안내 Text 자체가 없는 빈 결과 화면 (문구 내용은 검사 대상이 아니다).
                    nodes.AsArray().Remove(nodes.AsArray().Single(n => (string)n!["id"]! == "empty"));
                    var rootChildren = nodes[0]!["children"]!.AsArray();
                    rootChildren.Remove(rootChildren.Single(c => (string)c! == "empty"));
                    break;
            }
        };

        var events = await SearchAsync(factory);
        var summary = events[^1].Data["summary"]!;
        Assert.True((bool)summary["fallbackUsed"]!);
        Assert.Equal(check, (string)summary["taskContract"]!["rejected"]![0]!);
        var result = Assert.Single(events, IsResult);
        if (fault == "score")
        {
            Assert.Equal(0.82, (double)result.Data["messages"]![0]!["createSurface"]!["dataModel"]!["results"]![0]!["score"]!);
        }
    }

    [Theory]
    [InlineData(false, 0.999)]
    [InlineData(true, 0.82)]
    public async Task Same_score_corruption_with_contract_off_and_on(bool enabled, double displayedScore)
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:EnableTaskContract"] = enabled.ToString());
        factory.Stubs.ChangeSurface = (surface, strategy) =>
        {
            if (strategy == "baseline")
            {
                surface["dataModel"]!["results"]![0]!["score"] = 0.999;
            }
        };

        var events = await SearchAsync(factory);
        var result = Assert.Single(events, IsResult);
        Assert.Equal(displayedScore, (double)result.Data["messages"]![0]!["createSurface"]!["dataModel"]!["results"]![0]!["score"]!);
        Assert.Equal(enabled, (bool)events[^1].Data["summary"]!["fallbackUsed"]!);
    }

    [Fact]
    public async Task Dynamic_strategy_passes_the_original_request_and_marks_success()
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:ComposeStrategy"] = "dynamic");
        var events = await SearchAsync(factory);
        var call = Assert.Single(factory.Stubs.Calls, c => c.Path.EndsWith("/compose", StringComparison.Ordinal));
        Assert.Equal("해안선", (string)call.Body!["options"]!["requestText"]!);
        Assert.True((bool)events[^1].Data["summary"]!["taskContract"]!["dynamic"]!);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Adaptive_grid_and_stage_outputs_use_issued_results(bool withScores)
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:ComposeStrategy"] = "adaptive");
        factory.Stubs.ChangeSurface = (surface, _) =>
        {
            var nodes = surface["components"]!.AsArray();
            nodes[4]!["component"] = "VideoGrid";
            nodes.RemoveAt(5);
            nodes[0]!["children"]!.AsArray().RemoveAt(3);
            if (withScores)
            {
                nodes.Add(JsonNode.Parse("""{"id":"chart","component":"VideoScoreChart","items":{"@path":"/results"},"selection":{"@path":"/selection"}}"""));
                nodes[0]!["children"]!.AsArray().Add("chart");
            }
        };

        var events = await SearchAsync(factory);
        var steps = events.Where(e => e.Type == "generation.state").ToList();
        Assert.Equal("해안선", (string)steps[1].Data["previousOutput"]!["query"]!);
        var search = steps[2].Data["previousOutput"]!;
        Assert.Equal(2, (int)search["videoCount"]!);
        Assert.DoesNotContain("sourceRef", search.ToJsonString(), StringComparison.Ordinal);
        var result = Assert.Single(events, IsResult);
        Assert.True(JsonNode.DeepEquals(search["results"], result.Data["messages"]![0]!["createSurface"]!["dataModel"]!["results"]));
        Assert.False((bool)events[^1].Data["summary"]!["fallbackUsed"]!);
        Assert.Equal("grid", (string)events[^1].Data["summary"]!["taskContract"]!["view"]!);
    }

    [Fact]
    public async Task Broken_template_is_never_published()
    {
        using var factory = new HarnessFactory();
        factory.Stubs.ChangeSurface = (surface, _) => surface["components"] = new JsonArray();
        var events = await SearchAsync(factory);
        Assert.Equal("UI_CONTRACT_INVALID", (string)events[^1].Data["code"]!);
        Assert.DoesNotContain(events, IsResult);
    }

    [Fact]
    public async Task Disabled_contract_still_checks_references()
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:EnableTaskContract"] = "false");
        factory.Stubs.ComposeUsesUnknownReference = true;
        var events = await SearchAsync(factory);
        var summary = events[^1].Data["summary"]!;
        Assert.True((bool)summary["fallbackUsed"]!);
        Assert.Null(summary["taskContract"]);
    }

    private static bool IsResult(SseEvent e) => e.Type == "a2ui.messages" &&
        ((string)e.Data["surfaceId"]!).StartsWith("result-", StringComparison.Ordinal);
}
