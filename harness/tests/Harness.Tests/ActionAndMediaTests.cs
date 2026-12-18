using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json.Nodes;
using Harness.Tests.Support;

namespace Harness.Tests;

public sealed class ActionAndMediaTests
{
    [Fact]
    public async Task Library_playback_supports_seeking_by_public_id()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var videos = await client.GetFromJsonAsync<JsonArray>("/api/library");
        var id = (string)videos![0]!["id"]!;
        using var request = new HttpRequestMessage(HttpMethod.Get, $"/api/library/{id}/play");
        request.Headers.Range = new RangeHeaderValue(20, 39);
        using var response = await client.SendAsync(request);
        Assert.Equal(HttpStatusCode.PartialContent, response.StatusCode);
        Assert.Equal(factory.VideoBytes[20..40], await response.Content.ReadAsByteArrayAsync());
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync("/api/library/invalid/play")).StatusCode);
    }

    [Fact]
    public async Task Library_preview_reads_only_the_versioned_jpeg()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var videos = await client.GetFromJsonAsync<JsonArray>("/api/library");
        var id = (string)videos![0]!["id"]!;
        var url = $"/api/library/{id}/preview";
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(url)).StatusCode);
        var file = Path.Combine(factory.WorkRoot, "preview-v1-9358db1f958cdf9ba441b5b9e308af1f0bf8ce3cb6e1b423da288df6613cbf2a.jpg");
        byte[] jpeg = [0xff, 0xd8, 0xff, 0xd9];
        await File.WriteAllBytesAsync(file, jpeg);
        using var response = await client.GetAsync(url);
        Assert.Equal("image/jpeg", response.Content.Headers.ContentType?.MediaType);
        Assert.Equal(jpeg, await response.Content.ReadAsByteArrayAsync());
    }

    [Fact]
    public async Task Library_exposes_only_public_metadata_and_rejects_invalid_previews()
    {
        var titles = Path.Combine(Path.GetTempPath(), $"titles-{Guid.NewGuid():N}.json");
        File.WriteAllText(titles, """{"public/a.webm": "해안선"}""");
        using var factory = new HarnessFactory(configure: settings => settings["Media:TitlesFile"] = titles);
        using var client = factory.CreateClient();
        File.Delete(titles);
        var videos = await client.GetFromJsonAsync<JsonArray>("/api/library");
        Assert.Equal(2, videos!.Count);
        Assert.Equal("해안선", (string)videos[0]!["title"]!);
        Assert.Equal("영상 02", (string)videos[1]!["title"]!);
        Assert.DoesNotContain("webm", videos.ToJsonString(), StringComparison.Ordinal);
        Assert.Matches("^[0-9a-f]{16}$", (string)videos[0]!["id"]!);
        Assert.NotEqual((string)videos[0]!["id"]!, (string)videos[1]!["id"]!);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync("/api/library/-1/preview")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync("/api/library/0000000000000000/preview")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync("/api/media/invalid/thumbnail")).StatusCode);
    }

    [Fact]
    public void Malformed_titles_file_fails_startup()
    {
        var titles = Path.Combine(Path.GetTempPath(), $"titles-{Guid.NewGuid():N}.json");
        File.WriteAllText(titles, """["not", "an", "object"]""");
        try
        {
            using var factory = new HarnessFactory(configure: settings => settings["Media:TitlesFile"] = titles);
            var ex = Assert.ThrowsAny<Exception>(() => factory.CreateClient());
            Assert.Contains("제목 파일 형식 오류", ex.ToString(), StringComparison.Ordinal);
        }
        finally
        {
            File.Delete(titles);
        }
    }

    private static async Task<(string Session, string GenerationId, List<SseEvent> Events)> CompletedGenerationAsync(HttpClient client)
    {
        var session = await HarnessApi.CreateSessionAsync(client);
        var generationId = await HarnessApi.StartGenerationAsync(client, session, "착륙");
        return (session, generationId, await HarnessApi.ReadEventsAsync(client, generationId));
    }

    private static JsonObject RefineAction(string session, string surfaceId, string name = "video.search.refine", JsonObject? context = null) => new()
    {
        ["sessionId"] = session,
        ["surfaceId"] = surfaceId,
        ["action"] = new JsonObject
        {
            ["name"] = name,
            ["surfaceId"] = surfaceId,
            ["sourceComponentId"] = "refine_button",
            ["timestamp"] = "2026-12-14T00:00:00Z",
            ["context"] = context ?? new JsonObject { ["query"] = "헬기 착륙" },
        },
    };

    [Fact]
    public async Task Refine_action_starts_new_generation_with_new_query()
    {
        // UC01-R8
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (session, generationId, _) = await CompletedGenerationAsync(client);

        var response = await client.PostAsJsonAsync("/api/actions", RefineAction(session, $"result-{generationId}"));
        Assert.Equal(HttpStatusCode.Accepted, response.StatusCode);
        var newId = (string)(await response.Content.ReadFromJsonAsync<JsonObject>())!["generationId"]!;
        var events = await HarnessApi.ReadEventsAsync(client, newId);

        Assert.NotEqual(generationId, newId);
        Assert.Equal("generation.completed", events[^1].Type);
        Assert.Equal("헬기 착륙", (string)factory.Stubs.Calls.Last(c => c.Path.EndsWith("v1/intent", StringComparison.Ordinal)).Body!["text"]!);
    }

    [Fact]
    public async Task Unknown_action_or_invalid_context_is_rejected()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (session, generationId, _) = await CompletedGenerationAsync(client);
        var surface = $"result-{generationId}";

        var unknown = await client.PostAsJsonAsync("/api/actions", RefineAction(session, surface, name: "system.exec"));
        var badContext = await client.PostAsJsonAsync("/api/actions", RefineAction(session, surface, context: new JsonObject { ["query"] = 3 }));

        Assert.Equal(HttpStatusCode.BadRequest, unknown.StatusCode);
        Assert.Equal(HttpStatusCode.BadRequest, badContext.StatusCode);
    }

    [Fact]
    public async Task Action_on_another_sessions_surface_is_not_found()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (_, generationId, _) = await CompletedGenerationAsync(client);
        var otherSession = await HarnessApi.CreateSessionAsync(client);

        var response = await client.PostAsJsonAsync("/api/actions", RefineAction(otherSession, $"result-{generationId}"));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    private static string FirstMatchRef(string generationId, List<SseEvent> events, int index = 0)
    {
        var result = events.Single(e => e.Type == "a2ui.messages" && (string)e.Data["surfaceId"]! == $"result-{generationId}");
        return (string)result.Data["messages"]![0]!["createSurface"]!["dataModel"]!["results"]![index]!["matchRef"]!;
    }

    [Fact]
    public async Task Media_sources_list_playback_variants_without_paths()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (_, generationId, events) = await CompletedGenerationAsync(client);
        var matchRef = FirstMatchRef(generationId, events, index: 1);

        var body = await client.GetStringAsync(new Uri($"/api/media/{matchRef}/sources", UriKind.Relative));
        var sources = JsonNode.Parse(body)!;

        Assert.Equal(45.5, (double)sources["durationSec"]!);
        var only = Assert.Single(sources["sources"]!.AsArray());
        Assert.Equal($"/api/media/{matchRef}/0", (string)only!["url"]!);
        Assert.Equal("video/webm; codecs=\"vp9, opus\"", (string)only["type"]!);
        Assert.DoesNotContain("public/", body, StringComparison.Ordinal);
        Assert.DoesNotContain("proxy", body, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(0, false)]
    [InlineData(1, true)]
    public async Task Media_variant_is_served_with_range_support(int hit, bool proxy)
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (_, generationId, events) = await CompletedGenerationAsync(client);
        var matchRef = FirstMatchRef(generationId, events, hit);

        using var request = new HttpRequestMessage(HttpMethod.Get, $"/api/media/{matchRef}/0");
        request.Headers.Range = new RangeHeaderValue(100, 199);
        using var response = await client.SendAsync(request);

        Assert.Equal(HttpStatusCode.PartialContent, response.StatusCode);
        Assert.Equal("video/webm", response.Content.Headers.ContentType?.MediaType);
        var expected = proxy ? factory.ProxyBytes : factory.VideoBytes;
        Assert.Equal(expected[100..200], await response.Content.ReadAsByteArrayAsync());
    }

    [Fact]
    public async Task Media_variant_index_out_of_range_is_not_found()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();
        var (_, generationId, events) = await CompletedGenerationAsync(client);

        var response = await client.GetAsync(new Uri($"/api/media/{FirstMatchRef(generationId, events)}/1", UriKind.Relative));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Theory]
    [InlineData("mr_ffffffffffffffffffffffffffffffff/sources")]
    [InlineData("mr_ffffffffffffffffffffffffffffffff/0")]
    [InlineData("..%2Fsecret.txt/0")]
    [InlineData("public%2Fa.webm/sources")]
    public async Task Unknown_or_path_like_media_reference_is_not_found(string path)
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();

        var response = await client.GetAsync(new Uri($"/api/media/{path}", UriKind.Relative));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }
}
