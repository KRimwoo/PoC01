using Harness.Tests.Support;

namespace Harness.Tests;

public sealed class PreviousResultTests
{
    [Fact]
    public async Task Followups_reuse_the_completed_session_only_and_clip_at_media_bounds()
    {
        using var app = new HarnessFactory();
        using var client = app.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);
        async Task<List<SseEvent>> Run(string id, string text) =>
            await HarnessApi.ReadEventsAsync(client, await HarnessApi.StartGenerationAsync(client, id, text));
        var initial = await Run(session, "해안선");
        Assert.Equal("generation.completed", initial[^1].Type);
        var other = await HarnessApi.CreateSessionAsync(client);
        Assert.Equal("generation.failed", (await Run(other, "두 번째 영상 자세히 보여줘"))[^1].Type);
        Assert.Equal("generation.failed", (await Run(session, "세 번째 영상 자세히 보여줘"))[^1].Type);
        var detail = await Run(session, "두 번째 영상 자세히 보여줘");
        Assert.Equal("generation.completed", detail[^1].Type);
        var pick = detail.Single(e => (string?)e.Data["state"] == "composing").Data["previousOutput"]!;
        Assert.Equal(18.5, (double)pick["results"]![0]!["startSec"]!);
        var extended = await Run(session, "앞뒤 30초도 같이 보여줘");
        var result = extended.Single(e => (string?)e.Data["state"] == "composing").Data["previousOutput"]!["results"]![0]!;
        Assert.Equal(0, (double)result["startSec"]!);
        Assert.Equal(45.5, (double)result["endSec"]!);
        Assert.NotEqual((string?)pick["results"]![0]!["matchRef"], (string?)result["matchRef"]);
        Assert.Single(app.Stubs.Calls, c => c.Path == "search.test/v1/search/text");
        app.Stubs.SearchResults = [];
        await Run(session, "다른 장면");
        Assert.Equal("generation.failed", (await Run(session, "첫 번째 영상 보여줘"))[^1].Type);
    }
}
