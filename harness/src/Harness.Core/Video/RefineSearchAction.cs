using System.Text.Json.Nodes;
using Harness.Core.Actions;

namespace Harness.Core.Video;

/// <summary>UC01-R8: 검색어 수정 Action으로 새 검색 Generation을 시작한다.</summary>
public sealed class RefineSearchAction : IActionHandler
{
    public string Name => "video.search.refine";

    public ActionDecision Decide(JsonObject? context)
    {
        if (context is null || context["query"] is not JsonValue value || !value.TryGetValue<string>(out var query))
        {
            return ActionDecision.Reject("context.query(문자열)가 필요하다.");
        }

        query = query.Trim();
        return query.Length is < 1 or > 500
            ? ActionDecision.Reject("검색어는 1~500자여야 한다.")
            : ActionDecision.StartGeneration(query);
    }
}
