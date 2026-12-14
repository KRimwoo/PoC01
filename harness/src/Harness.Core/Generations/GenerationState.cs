namespace Harness.Core.Generations;

/// <summary>
/// Generation 생명주기 상태 (docs/ARCHITECTURE.md §5, docs/CONTRACTS.md §1.2).
/// </summary>
public enum GenerationState
{
    Accepted,
    Planning,
    Searching,
    Composing,
    Completed,
    Failed,
    Cancelled,
}

public static class GenerationStates
{
    /// <summary>종료 상태 이후에는 어떤 이벤트도 송신하지 않는다.</summary>
    public static bool IsTerminal(GenerationState state) =>
        state is GenerationState.Completed or GenerationState.Failed or GenerationState.Cancelled;
}
