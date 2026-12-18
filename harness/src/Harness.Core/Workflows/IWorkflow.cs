using System.Text.Json.Nodes;
using Harness.Core.Generations;

namespace Harness.Core.Workflows;

/// <summary>의도(workflow)별 업무 실행. 공통 파이프라인이 Progress 생성·의도 추론 뒤에 호출한다.</summary>
public interface IWorkflow
{
    string Id { get; }

    Task<WorkflowOutcome> RunAsync(WorkflowContext context, CancellationToken ct);
}

public sealed record WorkflowOutcome(int ResultCount, bool FallbackUsed, JsonObject Diagnostics, JsonObject? TaskContract = null);
