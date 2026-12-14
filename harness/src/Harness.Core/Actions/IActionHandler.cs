using System.Text.Json.Nodes;

namespace Harness.Core.Actions;

/// <summary>
/// 렌더러 Action 처리 (CONTRACTS §5). 허용 목록은 등록된 처리기의 Name이다.
/// 처리기는 context를 검증하고, 새 Generation이 필요하면 요청 텍스트를 돌려준다.
/// </summary>
public interface IActionHandler
{
    string Name { get; }

    ActionDecision Decide(JsonObject? context);
}

public sealed record ActionDecision(bool Accepted, string? NewRequestText, string? Error)
{
    public static ActionDecision Reject(string error) => new(false, null, error);

    public static ActionDecision StartGeneration(string text) => new(true, text, null);
}
