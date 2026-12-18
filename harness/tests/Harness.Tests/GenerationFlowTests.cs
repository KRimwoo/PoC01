using System.Net;
using System.Net.Http.Json;
using System.Text.Json.Nodes;
using Harness.Core.Video;
using Harness.Tests.Support;

namespace Harness.Tests;

/// <summary>UC01 처리 시퀀스 (ARCHITECTURE §4)와 SSE 계약 (CONTRACTS §1.2).</summary>
public sealed class GenerationFlowTests
{
    [Fact]
    public async Task Normal_flow_streams_progress_before_results_and_completes()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "착륙 직전 측풍 장면");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal(
            [
                "generation.started", "generation.state", "a2ui.messages", "generation.state", "a2ui.messages",
                "generation.state", "a2ui.messages", "a2ui.messages", "a2ui.messages", "generation.completed",
            ],
            events.Select(e => e.Type));
        Assert.Equal(Enumerable.Range(1, events.Count).Select(i => $"{generationId}:{i}"), events.Select(e => e.Id));

        var times = events.Where(e => e.Type is "generation.state" or "generation.completed")
            .Select(e => (long)e.Data["elapsedMs"]!).ToList();
        Assert.True(times[0] >= 0);
        Assert.Equal(times.Order(), times);

        // UC01-R1: Progress Surface가 결과 Surface보다 먼저 온다.
        var surfaces = events.Where(e => e.Type == "a2ui.messages").Select(e => (string)e.Data["surfaceId"]!).ToList();
        Assert.Equal($"progress-{generationId}", surfaces[0]);
        Assert.True(surfaces.IndexOf($"progress-{generationId}") < surfaces.IndexOf($"result-{generationId}"));

        var completed = events[^1].Data["summary"]!;
        Assert.Equal(2, (int)completed["resultCount"]!);
        Assert.False((bool)completed["fallbackUsed"]!);
    }

    [Fact]
    public async Task Results_carry_issued_match_refs_and_search_scores_but_no_source_paths()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "헬기 착륙");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        var result = events.Single(e => e.Type == "a2ui.messages" && (string)e.Data["surfaceId"]! == $"result-{generationId}");
        var items = result.Data["messages"]![0]!["createSurface"]!["dataModel"]!["results"]!.AsArray();
        Assert.All(items, item => Assert.True(MatchRefs.IsWellFormed((string)item!["matchRef"]!)));
        Assert.Equal([0.82, 0.74], items.Select(i => (double)i!["score"]!));   // UC01-R2
        Assert.Equal([4.0, 18.5], items.Select(i => (double)i!["startSec"]!));

        // CLAUDE.md §2.3: 영상 경로는 브라우저로 가지 않는다.
        Assert.All(events, e => Assert.DoesNotContain("public/", e.Data.ToJsonString(), StringComparison.Ordinal));
        var composeCall = factory.Stubs.Calls.Single(c => c.Path.EndsWith("v1/surfaces/compose", StringComparison.Ordinal));
        Assert.DoesNotContain("public/", composeCall.Body!.ToJsonString(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task Fallback_only_strategy_composes_from_template_without_llm()
    {
        // ADR-010: 프로파일 설정이 fallback_only면 결과 화면을 LLM 없이 검증된 템플릿으로만 만든다.
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:ComposeStrategy"] = "fallback_only");
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal("generation.completed", events[^1].Type);
        Assert.Equal(["fallback_only"], factory.Stubs.Calls
            .Where(c => c.Path.EndsWith("v1/surfaces/compose", StringComparison.Ordinal))
            .Select(c => (string)c.Body!["options"]!["strategy"]!));
    }

    [Fact]
    public async Task Unissued_match_ref_in_generated_ui_is_replaced_by_fallback()
    {
        // UC01-R4: 이 Generation에서 발급된 matchRef만 참조할 수 있다.
        using var factory = new HarnessFactory();
        factory.Stubs.ComposeUsesUnknownReference = true;
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        var result = events.Single(e => e.Type == "a2ui.messages" && (string)e.Data["surfaceId"]! == $"result-{generationId}");
        Assert.DoesNotContain("mr_" + new string('0', 32), result.Data.ToJsonString(), StringComparison.Ordinal);
        Assert.True((bool)events[^1].Data["summary"]!["fallbackUsed"]!);
        Assert.Equal(["baseline", "fallback_only"], factory.Stubs.Calls
            .Where(c => c.Path.EndsWith("v1/surfaces/compose", StringComparison.Ordinal))
            .Select(c => (string)c.Body!["options"]!["strategy"]!));

        var debug = await client.GetFromJsonAsync<JsonObject>($"/api/debug/generations/{generationId}");
        Assert.Single(debug!["diagnostics"]!["rejectedReferences"]!.AsArray());
    }

    [Fact]
    public async Task Search_service_error_fails_generation_and_shows_failure_progress()
    {
        // UC01-R6
        using var factory = new HarnessFactory();
        factory.Stubs.SearchOverride = (_, _) => Task.FromResult(StubServices.Problem(500, "BACKEND_ERROR"));
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal("generation.failed", events[^1].Type);
        Assert.Equal("SEARCH_FAILED", (string)events[^1].Data["code"]!);
        var lastProgress = events.Last(e => e.Type == "a2ui.messages");
        Assert.Equal("failed", (string)lastProgress.Data["messages"]![0]!["updateDataModel"]!["value"]!["stage"]!);
        Assert.DoesNotContain(events, e => e.Type == "a2ui.messages" && ((string)e.Data["surfaceId"]!).StartsWith("result-", StringComparison.Ordinal));
    }

    [Theory]
    [InlineData("""{"results":[{"sourceRef":1,"startSec":9,"endSec":3}],"elapsedMs":-1}""", "SEARCH_FAILED")]
    [InlineData("""{"results":[{"sourceRef":"../etc/passwd","startSec":0,"endSec":3,"score":0.5}],"index":{"backend":"m","model":"m","collection":"m"},"elapsedMs":1}""", "SEARCH_RESPONSE_INVALID")]
    [InlineData("""{"results":[{"sourceRef":"public/a.webm","startSec":9,"endSec":3,"score":0.5}],"index":{"backend":"m","model":"m","collection":"m"},"elapsedMs":1}""", "SEARCH_RESPONSE_INVALID")]
    [InlineData("""{"results":[{"sourceRef":"public/not-ingested.mp4","startSec":0,"endSec":3,"score":0.5}],"index":{"backend":"m","model":"m","collection":"m"},"elapsedMs":1}""", "MEDIA_NOT_PREPARED")]
    public async Task Contract_violating_search_response_fails_generation(string body, string expectedCode)
    {
        using var factory = new HarnessFactory();
        factory.Stubs.SearchOverride = (_, _) => Task.FromResult(StubServices.Json(JsonNode.Parse(body)!));
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal("generation.failed", events[^1].Type);
        Assert.Equal(expectedCode, (string)events[^1].Data["code"]!);
    }

    [Fact]
    public async Task Intent_outside_allowed_workflows_is_rejected()
    {
        using var factory = new HarnessFactory();
        factory.Stubs.IntentWorkflow = "admin.delete.v1";
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal("INTENT_REJECTED", (string)events[^1].Data["code"]!);
        Assert.DoesNotContain(factory.Stubs.Calls, c => c.Path.EndsWith("v1/search/text", StringComparison.Ordinal));
    }

    [Fact]
    public async Task Reconnect_with_last_event_id_replays_only_later_events()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);
        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");
        var all = await HarnessApi.ReadEventsAsync(client, generationId);

        var replay = await HarnessApi.ReadEventsAsync(client, generationId, lastEventId: $"{generationId}:3");

        Assert.Equal(all.Skip(3).Select(e => e.Id), replay.Select(e => e.Id));
        Assert.Empty(await HarnessApi.ReadEventsAsync(client, generationId, lastEventId: all[^1].Id));
    }

    [Fact]
    public async Task Cancel_stops_running_generation()
    {
        using var factory = new HarnessFactory();
        var searchStarted = new TaskCompletionSource();
        factory.Stubs.SearchOverride = async (_, ct) =>
        {
            searchStarted.SetResult();
            await Task.Delay(Timeout.Infinite, ct);
            throw new InvalidOperationException("unreachable");
        };
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);
        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q");

        await searchStarted.Task.WaitAsync(TimeSpan.FromSeconds(10));
        var cancel = await client.PostAsync(new Uri($"/api/generations/{generationId}/cancel", UriKind.Relative), null);
        var events = await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal(HttpStatusCode.Accepted, cancel.StatusCode);
        Assert.Equal("generation.cancelled", events[^1].Type);
        var again = await client.PostAsync(new Uri($"/api/generations/{generationId}/cancel", UriKind.Relative), null);
        Assert.Equal(HttpStatusCode.Conflict, again.StatusCode);
    }

    [Fact]
    public async Task Scenarios_are_forwarded_in_mock_profile()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var generationId = await HarnessApi.StartGenerationAsync(client, session, "q", new JsonObject { ["search"] = "slow:10", ["llm"] = "normal" });
        await HarnessApi.ReadEventsAsync(client, generationId);

        Assert.Equal("slow:10", factory.Stubs.Calls.Single(c => c.Path.EndsWith("v1/search/text", StringComparison.Ordinal)).Scenario);
        Assert.Equal("normal", factory.Stubs.Calls.Single(c => c.Path.EndsWith("v1/surfaces/compose", StringComparison.Ordinal)).Scenario);
    }

    [Fact]
    public async Task Scenarios_are_rejected_outside_mock_profile()
    {
        using var factory = new HarnessFactory(profile: "local-ai");
        factory.Stubs.SearchProvider = "sentrysearch";
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var response = await HarnessApi.PostGenerationAsync(client, session, "q", new JsonObject { ["search"] = "empty" });

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Theory]
    [InlineData("")]
    [InlineData("   ")]
    public async Task Blank_request_text_is_rejected(string text)
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);

        var response = await HarnessApi.PostGenerationAsync(client, session, text);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Unknown_session_is_not_found_and_unknown_fields_are_rejected()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();

        var unknownSession = await HarnessApi.PostGenerationAsync(client, "ses_unknown", "q");
        var extraField = await client.PostAsJsonAsync("/api/generations", new JsonObject
        {
            ["sessionId"] = "x",
            ["text"] = "q",
            ["rendererCapabilities"] = HarnessApi.Capabilities.DeepClone(),
            ["filePath"] = "/etc",
        });

        Assert.Equal(HttpStatusCode.NotFound, unknownSession.StatusCode);
        Assert.Equal(HttpStatusCode.BadRequest, extraField.StatusCode);
    }
}
