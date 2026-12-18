using System.Text.Json.Nodes;

namespace Harness.Core.Video;

/// <summary>UC01의 초기 표시 계약. SDK 검증 후 단일 createSurface 안에서 실제로 연결된 구성만 검사한다.</summary>
internal static class VideoTaskContract
{
    public static string[] Check(JsonArray messages, string surfaceId, JsonArray expected, string query)
    {
        if (messages.Count != 1 || messages[0] is not JsonObject envelope ||
            envelope["createSurface"] is not JsonObject surface || Text(surface["surfaceId"]) != surfaceId ||
            surface["dataModel"] is not JsonObject model || surface["components"] is not JsonArray components)
        {
            return ["surface"];
        }

        var nodes = new Dictionary<string, JsonObject>(StringComparer.Ordinal);
        foreach (var item in components)
        {
            if (item is not JsonObject node || Text(node["id"]) is not { } id || !nodes.TryAdd(id, node))
            {
                return ["surface"];
            }
        }

        // 분리된 컴포넌트나 중복 배치를 정상 화면으로 인정하지 않는다.
        var pending = new Stack<string>();
        pending.Push("root");
        var seen = new HashSet<string>(StringComparer.Ordinal);
        while (pending.TryPop(out var id))
        {
            if (!seen.Add(id) || !nodes.TryGetValue(id, out var node))
            {
                return ["surface"];
            }

            if (Text(node["component"]) is "Row" or "Column" && node["children"] is JsonArray children)
            {
                foreach (var child in children)
                {
                    pending.Push(Text(child) ?? "");
                }
            }
            else if (Text(node["component"]) is "Button" or "Card" && Text(node["child"]) is { } child)
            {
                pending.Push(child);
            }
        }

        if (seen.Count != nodes.Count)
        {
            return ["surface"];
        }

        var errors = new List<string>();
        var lists = nodes.Values.Where(n => Text(n["component"]) == "VideoResultList").ToArray();
        var grids = nodes.Values.Where(n => Text(n["component"]) == "VideoGrid").ToArray();
        var players = nodes.Values.Where(n => Text(n["component"]) == "VideoPlayer").ToArray();
        var charts = nodes.Values.Where(n => Text(n["component"]) == "VideoScoreChart").ToArray();
        if (grids.Length > 0)
        {
            // VideoGrid embeds the segment player in its enlargement dialog.
            if (grids.Length != 1 || lists.Length + players.Length != 0 || expected.Count < 2)
            {
                errors.Add("surface");
            }

            lists = grids;
        }

        var comparisons = nodes.Values.Where(n => Text(n["component"]) == "VideoMetrics").ToArray();
        string[] fields = ["peakAltitudeM", "deltaAltitudeM", "rotationDps", "jitterDps"];
        if (comparisons.Length > 1 || comparisons.Length == 1 &&
            (!Bound(comparisons[0]["items"], "/results") || !Bound(comparisons[0]["selection"], "/selection") ||
             !fields.Any(field => expected.Count(row => row?[field]?.GetValueKind() == System.Text.Json.JsonValueKind.Number) >= 2)))
        {
            errors.Add("metrics");
        }

        if (charts.Length > 1 || charts.Length == 1 && (expected.Count == 0 ||
            expected.Any(item => item?["score"]?.GetValueKind() != System.Text.Json.JsonValueKind.Number) ||
            !Bound(charts[0]["items"], "/results") || !Bound(charts[0]["selection"], "/selection")))
        {
            errors.Add("chart");
        }

        if (expected.Count == 0)
        {
            // 안내 문구 내용(언어·표현)은 검사하지 않는다. 버튼 라벨이 아닌 Text가 하나 이상 있어야 한다.
            var buttonLabels = nodes.Values.Where(n => Text(n["component"]) == "Button")
                .Select(n => Text(n["child"])).OfType<string>().ToHashSet(StringComparer.Ordinal);
            if (lists.Length + players.Length > 0 || model["results"] is JsonArray { Count: > 0 } ||
                !nodes.Values.Any(n => Text(n["component"]) == "Text" && !buttonLabels.Contains(Text(n["id"]) ?? "")))
            {
                errors.Add("empty");
            }
        }
        else
        {
            if (lists.Length != 1 || !Bound(lists[0]["items"], "/results") ||
                !JsonNode.DeepEquals(model["results"], expected))
            {
                errors.Add("results");
            }

            var first = expected[0]!;
            if (lists.Length != 1 || !Bound(lists[0]["selection"], "/selection") ||
                (grids.Length == 0 && (players.Length != 1 || !Bound(players[0]["source"], "/selection"))) ||
                model["selection"] is not JsonObject selection ||
                !JsonNode.DeepEquals(selection["matchRef"], first["matchRef"]) ||
                !JsonNode.DeepEquals(selection["startSec"], first["startSec"]) ||
                !JsonNode.DeepEquals(selection["endSec"], first["endSec"]))
            {
                errors.Add("playback");
            }
        }

        if (model["refine"] is not JsonObject refine || Text(refine["query"]) != query ||
            !nodes.Values.Any(n => Text(n["component"]) == "TextField" && Bound(n["value"], "/refine/query")) ||
            !nodes.Values.Any(n => Text(n["component"]) == "Button" && n["action"] is JsonObject action &&
                action["event"] is JsonObject evt && Text(evt["name"]) == "video.search.refine" &&
                evt["context"] is JsonObject context && Bound(context["query"], "/refine/query")))
        {
            errors.Add("refine");
        }

        return [.. errors];
    }

    private static bool Bound(JsonNode? node, string path) =>
        node is JsonObject binding && Text(binding["@path"]) == path;

    private static string? Text(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<string>(out var text) ? text : null;
}
