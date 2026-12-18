using System.Net;
using System.Text;
using System.Text.Json.Nodes;

namespace Harness.Tests.Support;

/// <summary>
/// a2ui-service·sentrysearch-service 계약을 흉내 내는 테스트용 HTTP 처리기. 호스트 이름으로 서비스를 구분한다.
/// </summary>
public sealed class StubServices
{
    public const string A2uiHost = "a2ui.test";
    public const string SearchHost = "search.test";

    public string LlmProvider { get; set; } = "mock";

    public string SearchProvider { get; set; } = "mock";

    public string EgressPolicy { get; set; } = "local-only";

    public string IntentWorkflow { get; set; } = "video.search.v1";

    /// <summary>compose가 baseline 전략일 때 첫 결과의 matchRef를 미발급 값으로 바꾼다.</summary>
    public bool ComposeUsesUnknownReference { get; set; }

    public Action<JsonObject, string>? ChangeSurface { get; set; }

    public Func<JsonObject, CancellationToken, Task<HttpResponseMessage>>? SearchOverride { get; set; }

    public JsonArray SearchResults { get; set; } =
    [
        new JsonObject { ["sourceRef"] = "public/a.webm", ["startSec"] = 4.0, ["endSec"] = 10.0, ["score"] = 0.82 },
        new JsonObject { ["sourceRef"] = "public/b.webm", ["startSec"] = 18.5, ["endSec"] = 30.0, ["score"] = 0.74 },
    ];

    public List<(string Path, string? Scenario, JsonObject? Body)> Calls { get; } = [];

    public HttpMessageHandler CreateHandler() => new Handler(this);

    internal async Task<HttpResponseMessage> HandleAsync(HttpRequestMessage request, CancellationToken ct)
    {
        var path = request.RequestUri!.AbsolutePath.TrimStart('/');
        var body = request.Content is null ? null : JsonNode.Parse(await request.Content.ReadAsStringAsync(ct).ConfigureAwait(false)) as JsonObject;
        var scenario = request.Headers.TryGetValues("X-Mock-Scenario", out var values) ? values.First() : null;
        lock (Calls)
        {
            Calls.Add(($"{request.RequestUri.Host}/{path}", scenario, body));
        }

        return (request.RequestUri.Host, path) switch
        {
            (_, "health/ready") => Json(new JsonObject { ["status"] = "ready" }),
            (A2uiHost, "v1/info") => Json(new JsonObject
            {
                ["llm"] = new JsonObject { ["provider"] = LlmProvider, ["model"] = "stub" },
                ["egressPolicy"] = EgressPolicy,
            }),
            (SearchHost, "v1/info") => Json(new JsonObject { ["provider"] = SearchProvider, ["egressPolicy"] = EgressPolicy }),
            (A2uiHost, "v1/intent") => Json(new JsonObject
            {
                ["intent"] = new JsonObject { ["workflow"] = IntentWorkflow, ["query"] = (string)body!["text"]!, ["topK"] = 5 },
                ["diagnostics"] = new JsonObject { ["attempts"] = 1 },
            }),
            (A2uiHost, "v1/surfaces/progress") => Json(new JsonObject { ["messages"] = Progress(body!) }),
            (A2uiHost, "v1/surfaces/compose") => Json(Compose(body!)),
            (SearchHost, "v1/search/text") => SearchOverride is not null
                ? await SearchOverride(body!, ct).ConfigureAwait(false)
                : Json(new JsonObject
                {
                    ["results"] = SearchResults.DeepClone(),
                    ["index"] = new JsonObject { ["backend"] = "mock", ["model"] = "mock", ["collection"] = "mock" },
                    ["elapsedMs"] = 1,
                }),
            _ => new HttpResponseMessage(HttpStatusCode.NotFound),
        };
    }

    public static HttpResponseMessage Json(JsonNode node, HttpStatusCode status = HttpStatusCode.OK) =>
        new(status) { Content = new StringContent(node.ToJsonString(), Encoding.UTF8, "application/json") };

    public static HttpResponseMessage Problem(int status, string code) =>
        Json(new JsonObject { ["status"] = status, ["code"] = code, ["detail"] = "stub error", ["title"] = code, ["type"] = "about:blank", ["traceId"] = "t" }, (HttpStatusCode)status);

    private static JsonArray Progress(JsonObject body)
    {
        var surfaceId = (string)body["surfaceId"]!;
        var data = new JsonObject { ["stage"] = (string)body["stage"]!, ["message"] = (string)body["message"]! };
        if (body["priorMessages"]!.AsArray().Count == 0)
        {
            return [new JsonObject
            {
                ["version"] = "1.0",
                ["createSurface"] = new JsonObject
                {
                    ["surfaceId"] = surfaceId,
                    ["components"] = new JsonArray(new JsonObject { ["id"] = "root", ["component"] = "Text", ["text"] = new JsonObject { ["@path"] = "/progress/message" } }),
                    ["dataModel"] = new JsonObject { ["progress"] = data },
                },
            }];
        }

        return [new JsonObject
        {
            ["version"] = "1.0",
            ["updateDataModel"] = new JsonObject { ["surfaceId"] = surfaceId, ["path"] = "/progress", ["value"] = data },
        }];
    }

    private JsonObject Compose(JsonObject body)
    {
        var results = body["results"]!.AsArray().DeepClone().AsArray();
        var strategy = (string)body["options"]!["strategy"]!;
        if (ComposeUsesUnknownReference && strategy == "baseline" && results.Count > 0)
        {
            results[0]!["matchRef"] = "mr_" + new string('0', 32);
        }

        var surface = JsonNode.Parse("""
            {
              "components": [
                {"id":"root","component":"Column","children":["field","button"]},
                {"id":"field","component":"TextField","value":{"@path":"/refine/query"}},
                {"id":"button","component":"Button","child":"label","action":{"event":{
                  "name":"video.search.refine","context":{"query":{"@path":"/refine/query"}}}}},
                {"id":"label","component":"Text","text":"다시 검색"}
              ],
              "dataModel":{"refine":{}}
            }
            """)!.AsObject();
        surface["surfaceId"] = body["surfaceId"]!.DeepClone();
        var model = surface["dataModel"]!;
        model["refine"]!["query"] = body["query"]!.DeepClone();
        model["results"] = results;
        var nodes = surface["components"]!.AsArray();
        var children = nodes[0]!["children"]!.AsArray();
        if (results.Count > 0)
        {
            children.Add("list");
            children.Add("player");
            nodes.Add(JsonNode.Parse("""{"id":"list","component":"VideoResultList","items":{"@path":"/results"},"selection":{"@path":"/selection"}}"""));
            nodes.Add(JsonNode.Parse("""{"id":"player","component":"VideoPlayer","source":{"@path":"/selection"}}"""));
            model["selection"] = results[0]!.DeepClone();
        }
        else
        {
            children.Add("empty");
            nodes.Add(JsonNode.Parse("""{"id":"empty","component":"Text","text":"검색 결과가 없습니다."}"""));
        }

        ChangeSurface?.Invoke(surface, strategy);
        return new JsonObject
        {
            ["messages"] = new JsonArray(new JsonObject { ["version"] = "1.0", ["createSurface"] = surface }),
            ["diagnostics"] = new JsonObject { ["attempts"] = strategy == "baseline" ? 1 : 0 },
            ["fallbackUsed"] = strategy == "fallback_only",
        };
    }

    private sealed class Handler(StubServices services) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            services.HandleAsync(request, cancellationToken);
    }
}
