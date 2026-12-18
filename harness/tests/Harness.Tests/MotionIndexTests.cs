using System.Text.Json;
using Harness.Core.Generations;
using Harness.Core.Video;
using Harness.Tests.Support;

namespace Harness.Tests;

public sealed class MotionIndexTests
{
    private sealed class Catalog : IMediaCatalog
    {
        public MediaEntry Find(string sourceRef) => new(sourceRef, 40, []);
    }

    private static MotionWindow[] Sample() =>
    [
        new("public/a.webm", 0, 10, "up", -4, 20, 16),
        new("public/a.webm", 10, 20, "unknown", 25, 8, 7),
        new("public/a.webm", 20, 30, "down", 8, 20, 18),
        new("public/a.webm", 30, 40, "up", -15, 20, 19),
    ];

    [Fact]
    public void Motion_ranks_by_image_scale_and_excludes_unreliable_windows()
    {
        var index = new MotionIndex(Sample(), new Catalog());
        var result = index.Search("영상만 보고 가장 급하게 상승하는 구간", 5);
        Assert.Equal(30, Assert.Single(result.Response.Results).StartSec);
        Assert.Equal(1, result.Unknown);
        Assert.Equal(20, Assert.Single(index.Search("하강", 5).Response.Results).StartSec);
        Assert.Contains("영상 추정", Assert.Single(result.Response.Evidence!), StringComparison.Ordinal);
        Assert.False(MotionIndex.IsRequested("고도가 가장 빠르게 오른 구간"));
        Assert.True(MotionIndex.IsRequested("고도가 오르는 것 같아 보이는 영상"));
        Assert.Throws<WorkflowFailureException>(() => index.Search("영상만 보고 고도 50미터 상승", 5));
        Assert.Throws<WorkflowFailureException>(() => index.Search("상승과 하강", 5));
        Assert.Throws<InvalidDataException>(() => new MotionIndex([Sample()[0] with { Agree = 2 }], new Catalog()));
    }

    [Theory]
    [InlineData("영상만 보고 고도가 상승하는 것 같은 장면을 찾아줘")]
    [InlineData("고도가 가장 빠르게 오른 구간을 보여줘")]
    public async Task Video_only_search_without_flight_data(string text)
    {
        var path = Path.GetTempFileName();
        try
        {
            await File.WriteAllTextAsync(path, JsonSerializer.Serialize(Sample()));
            using var app = new HarnessFactory(configure: settings => settings["Media:MotionIndexFile"] = path);
            using var client = app.CreateClient();
            var session = await HarnessApi.CreateSessionAsync(client);
            var events = await HarnessApi.ReadEventsAsync(client, await HarnessApi.StartGenerationAsync(client, session, text));
            Assert.Equal("generation.completed", events[^1].Type);
            var output = events.Single(e => (string?)e.Data["state"] == "composing").Data["previousOutput"]!;
            Assert.Equal("motion", (string?)output["backend"]);
            Assert.False((bool)output["motion"]!["usedTelemetry"]!);
            Assert.Null(output["results"]![0]!["score"]);
            var match = (string)output["results"]![0]!["matchRef"]!;
            using var invalid = await client.GetAsync($"/api/media/{match}/thumbnail?frame=outside");
            Assert.Equal(System.Net.HttpStatusCode.BadRequest, invalid.StatusCode);
            Assert.DoesNotContain(app.Stubs.Calls, c => c.Path == "search.test/v1/search/text");
        }
        finally
        {
            File.Delete(path);
        }
    }
}
