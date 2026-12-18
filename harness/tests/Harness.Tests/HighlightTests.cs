using Harness.Tests.Support;

namespace Harness.Tests;

public sealed class HighlightTests
{
    [Theory]
    [InlineData("전체 영상에서 평소와 다른 장면을 찾아줘", true)]
    [InlineData("특이한 장면을 보여줘", true)]
    [InlineData("차량이 나오는 특이한 장면을 보여줘", false)]
    [InlineData("흔들리는 장면 찾아줘", false)]
    public async Task Only_global_requests_use_highlights(string text, bool expected)
    {
        using var app = new HarnessFactory();
        using var client = app.CreateClient();
        var session = await HarnessApi.CreateSessionAsync(client);
        var events = await HarnessApi.ReadEventsAsync(client, await HarnessApi.StartGenerationAsync(client, session, text));
        var call = Assert.Single(app.Stubs.Calls, c => c.Path == "search.test/v1/search/text");
        Assert.Equal(expected, (bool)call.Body!["highlights"]!);
        var output = events.Single(e => (string?)e.Data["state"] == "composing").Data["previousOutput"]!;
        Assert.Equal(expected, (bool)output["highlights"]!);
        var first = output["results"]![0]!;
        Assert.Equal(expected, first["score"] is null);
        if (expected) Assert.Contains("평균 거리", (string)first["evidence"]!, StringComparison.Ordinal);
    }
}
