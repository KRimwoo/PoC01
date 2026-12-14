using System.Net.Http.Json;
using System.Text.Json.Nodes;

namespace Harness.Tests.Support;

public sealed record SseEvent(string? Id, string Type, JsonObject Data);

/// <summary>Renderer가 쓰는 Harness API 호출 도우미.</summary>
public static class HarnessApi
{
    public static readonly JsonObject Capabilities = new()
    {
        ["1.0"] = new JsonObject
        {
            ["supportedCatalogIds"] = new JsonArray(
                "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json",
                "https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json"),
        },
    };

    public static async Task<string> CreateSessionAsync(HttpClient client)
    {
        var response = await client.PostAsync(new Uri("/api/sessions", UriKind.Relative), null);
        response.EnsureSuccessStatusCode();
        return (string)(await response.Content.ReadFromJsonAsync<JsonObject>())!["sessionId"]!;
    }

    public static Task<HttpResponseMessage> PostGenerationAsync(HttpClient client, string sessionId, string text, JsonObject? scenarios = null) =>
        client.PostAsJsonAsync("/api/generations", new JsonObject
        {
            ["sessionId"] = sessionId,
            ["text"] = text,
            ["rendererCapabilities"] = Capabilities.DeepClone(),
            ["scenarios"] = scenarios,
        });

    public static async Task<string> StartGenerationAsync(HttpClient client, string sessionId, string text, JsonObject? scenarios = null)
    {
        var response = await PostGenerationAsync(client, sessionId, text, scenarios);
        Assert.Equal(System.Net.HttpStatusCode.Accepted, response.StatusCode);
        return (string)(await response.Content.ReadFromJsonAsync<JsonObject>())!["generationId"]!;
    }

    /// <summary>종료 이벤트까지(또는 maxEvents개까지) SSE를 읽는다.</summary>
    public static async Task<List<SseEvent>> ReadEventsAsync(HttpClient client, string generationId, string? lastEventId = null, int maxEvents = int.MaxValue)
    {
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        using var request = new HttpRequestMessage(HttpMethod.Get, $"/api/generations/{generationId}/events");
        if (lastEventId is not null)
        {
            request.Headers.Add("Last-Event-ID", lastEventId);
        }

        using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cts.Token);
        response.EnsureSuccessStatusCode();
        Assert.Equal("text/event-stream", response.Content.Headers.ContentType?.MediaType);
        using var reader = new StreamReader(await response.Content.ReadAsStreamAsync(cts.Token));
        var events = new List<SseEvent>();
        string? id = null, type = null, data = null;
        while (events.Count < maxEvents && await reader.ReadLineAsync(cts.Token) is { } line)
        {
            if (line.Length == 0)
            {
                if (type is not null && type != "heartbeat")
                {
                    events.Add(new SseEvent(id, type, JsonNode.Parse(data!)!.AsObject()));
                    if (type is "generation.completed" or "generation.failed" or "generation.cancelled")
                    {
                        break;
                    }
                }

                id = type = data = null;
                continue;
            }

            var separator = line.IndexOf(": ", StringComparison.Ordinal);
            var (field, value) = (line[..separator], line[(separator + 2)..]);
            switch (field)
            {
                case "id": id = value; break;
                case "event": type = value; break;
                case "data": data = value; break;
            }
        }

        return events;
    }
}
