namespace Harness.Core.Generations;

/// <summary>Generation을 failed로 끝내는 오류. Code는 generation.failed 이벤트와 저장소에 기록된다.</summary>
public sealed class WorkflowFailureException(string code, string message, Exception? inner = null)
    : Exception(message, inner)
{
    public string Code { get; } = code;
}

public static class FailureCodes
{
    public static readonly string IntentFailed = "INTENT_FAILED";
    public static readonly string IntentRejected = "INTENT_REJECTED";
    public static readonly string SearchFailed = "SEARCH_FAILED";
    public static readonly string SearchResponseInvalid = "SEARCH_RESPONSE_INVALID";
    public static readonly string ComposeFailed = "COMPOSE_FAILED";
    public static readonly string UiReferenceInvalid = "UI_REFERENCE_INVALID";
    public static readonly string Internal = "INTERNAL_ERROR";
}
