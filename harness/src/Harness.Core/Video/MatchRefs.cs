using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using Harness.Core.Generations;

namespace Harness.Core.Video;

/// <summary>
/// matchRef: 브라우저가 아는 유일한 영상 참조 (CLAUDE.md §2.3). sourceRef는 Harness 저장소에만 있다.
/// </summary>
public static partial class MatchRefs
{
    public static string New() => "mr_" + Ids.NewRandomToken();

    public static bool IsWellFormed(string value) => Pattern().IsMatch(value);

    /// <summary>
    /// UI 메시지에서 matchRef로 쓰인 값을 모두 찾는다: "matchRef" 키의 값 전부와, matchRef 형식에 맞는 모든 문자열.
    /// </summary>
    public static IReadOnlySet<string> FindReferences(JsonNode? node)
    {
        var found = new HashSet<string>(StringComparer.Ordinal);
        Walk(node, found);
        return found;
    }

    private static void Walk(JsonNode? node, HashSet<string> found)
    {
        switch (node)
        {
            case JsonObject obj:
                foreach (var (key, value) in obj)
                {
                    if (key == "matchRef")
                    {
                        found.Add(value is JsonValue v && v.TryGetValue<string>(out var s) ? s : value?.ToJsonString() ?? "null");
                    }

                    Walk(value, found);
                }

                break;
            case JsonArray array:
                foreach (var item in array)
                {
                    Walk(item, found);
                }

                break;
            case JsonValue value when value.TryGetValue<string>(out var text) && IsWellFormed(text):
                found.Add(text);
                break;
        }
    }

    [GeneratedRegex("^mr_[0-9a-f]{32}$", RegexOptions.CultureInvariant)]
    private static partial Regex Pattern();
}
