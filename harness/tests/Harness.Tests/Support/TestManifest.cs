using System.Text.Json.Nodes;

namespace Harness.Tests.Support;

/// <summary>contracts/media-manifest.schema.json 형식의 테스트 manifest.</summary>
internal static class TestManifest
{
    public static JsonObject Item(string sourceRef, double durationSec, params (string Root, string Ref, string Mime, string Role)[] playback) => new()
    {
        ["sourceRef"] = sourceRef,
        ["sizeBytes"] = 1000,
        ["mtimeNs"] = 1,
        ["probe"] = new JsonObject
        {
            ["container"] = "webm",
            ["videoCodec"] = "vp9",
            ["audioCodec"] = null,
            ["width"] = 320,
            ["height"] = 240,
            ["durationSec"] = durationSec,
            ["startOffsetSec"] = 0.0,
        },
        ["index"] = new JsonObject { ["root"] = "source", ["ref"] = sourceRef },
        ["playback"] = new JsonArray([.. playback.Select(p => (JsonNode)new JsonObject
        {
            ["root"] = p.Root, ["ref"] = p.Ref, ["mimeType"] = p.Mime, ["role"] = p.Role,
        })]),
    };

    public static string Json(params JsonObject[] items) => new JsonObject
    {
        ["version"] = 1,
        ["generatedAt"] = "2026-12-14T00:00:00Z",
        ["configSha256"] = new string('0', 64),
        ["engine"] = new JsonObject { ["probe"] = "pyav test", ["transcoder"] = "imageio-ffmpeg test" },
        ["items"] = new JsonArray([.. items]),
    }.ToJsonString();
}
