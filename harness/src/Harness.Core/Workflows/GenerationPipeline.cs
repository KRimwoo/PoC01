using System.Collections.Concurrent;
using System.Text.Json.Nodes;
using Harness.Core.Generations;
using Harness.Core.Services;
using Harness.Core.Sessions;
using Microsoft.Extensions.Logging;

namespace Harness.Core.Workflows;

/// <summary>
/// 업무 중립 Generation 파이프라인 (ARCHITECTURE §4): Progress 생성 → 의도 추론 → 의도 재검증 → 업무 실행 → 종료 이벤트.
/// 세션당 활성 Generation은 1개이며, 새 요청이 오면 기존 Generation을 취소한다 (ARCHITECTURE §5).
/// </summary>
public sealed partial class GenerationPipeline(
    IGenerationStore store,
    LiveEventHub hub,
    IUiService ui,
    IEnumerable<IWorkflow> workflows,
    GenerationOptions options,
    TimeProvider clock,
    ILogger<GenerationPipeline> logger)
{
    private readonly IReadOnlyDictionary<string, IWorkflow> _workflows = workflows.ToDictionary(w => w.Id, StringComparer.Ordinal);
    private readonly ConcurrentDictionary<string, Running> _running = new();
    private readonly ConcurrentDictionary<string, string> _activeBySession = new();

    public IReadOnlyCollection<string> WorkflowIds => [.. _workflows.Keys];

    public async Task<GenerationRecord> StartAsync(
        SessionRecord session, string text, JsonObject rendererCapabilities, ServiceScenarios scenarios, CancellationToken ct, IReadOnlySet<string>? sources = null)
    {
        var generation = new GenerationRecord(
            Ids.NewGenerationId(), session.SessionId, GenerationState.Accepted, text, rendererCapabilities,
            clock.GetUtcNow(), EndedAt: null, ErrorCode: null)
        { Sources = sources };
        await store.CreateGenerationAsync(generation, ct).ConfigureAwait(false);

        var emitter = new GenerationEmitter(generation.GenerationId, store, hub, clock);
        await emitter.EmitAsync(
            GenerationEventTypes.Started,
            new JsonObject { ["generationId"] = generation.GenerationId, ["state"] = "accepted" },
            ct).ConfigureAwait(false);

        if (_activeBySession.TryGetValue(session.SessionId, out var previous))
        {
            Cancel(previous);
        }

        _activeBySession[session.SessionId] = generation.GenerationId;
        var cts = new CancellationTokenSource();
        var task = Task.Run(() => RunAsync(generation, emitter, scenarios, cts.Token), CancellationToken.None);
        _running[generation.GenerationId] = new Running(cts, task);
        return generation;
    }

    /// <summary>진행 중이면 취소를 요청하고 true. 이미 끝났거나 없으면 false.</summary>
    public bool Cancel(string generationId)
    {
        if (!_running.TryGetValue(generationId, out var running))
        {
            return false;
        }

        running.Cts.Cancel();
        return true;
    }

    /// <summary>테스트·종료 처리용: 진행 중인 모든 Generation이 끝날 때까지 기다린다.</summary>
    public Task WhenIdleAsync() => Task.WhenAll(_running.Values.Select(r => r.Task));

    private async Task RunAsync(GenerationRecord generation, GenerationEmitter emitter, ServiceScenarios scenarios, CancellationToken ct)
    {
        var progress = new ProgressSurface($"progress-{generation.GenerationId}", generation, store, emitter, ui);
        try
        {
            await SetStateAsync(store, emitter, GenerationState.Planning, "의도 추론", ct).ConfigureAwait(false);
            await progress.UpdateAsync("planning", "요청을 분석하고 있습니다.", ct).ConfigureAwait(false);

            var intent = await InferIntentAsync(generation, scenarios, ct).ConfigureAwait(false);
            await store.SetGenerationIntentAsync(
                generation.GenerationId,
                new JsonObject { ["workflow"] = intent.Workflow, ["query"] = intent.Query, ["topK"] = intent.TopK },
                ct).ConfigureAwait(false);

            var context = new WorkflowContext(generation, intent, scenarios, emitter, store, ui, progress);
            var outcome = await _workflows[intent.Workflow].RunAsync(context, ct).ConfigureAwait(false);

            await store.UpdateGenerationStateAsync(generation.GenerationId, GenerationState.Completed, null, CancellationToken.None).ConfigureAwait(false);
            var summary = new JsonObject { ["resultCount"] = outcome.ResultCount, ["fallbackUsed"] = outcome.FallbackUsed };
            if (outcome.TaskContract is not null)
            {
                summary["taskContract"] = outcome.TaskContract.DeepClone();
            }

            await emitter.EmitAsync(
                GenerationEventTypes.Completed,
                new JsonObject
                {
                    ["generationId"] = generation.GenerationId,
                    ["summary"] = summary,
                },
                CancellationToken.None).ConfigureAwait(false);
            await store.SetGenerationDiagnosticsAsync(generation.GenerationId, outcome.Diagnostics, CancellationToken.None).ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            await FinishAsync(generation, emitter, GenerationState.Cancelled, null, null).ConfigureAwait(false);
        }
        catch (WorkflowFailureException failure)
        {
            LogFailed(logger, failure, generation.GenerationId, failure.Code);
            await TryShowFailureAsync(progress, failure.Message).ConfigureAwait(false);
            await FinishAsync(generation, emitter, GenerationState.Failed, failure.Code, failure.Message).ConfigureAwait(false);
        }
#pragma warning disable CA1031 // 백그라운드 작업의 최종 방어선: 어떤 예외든 failed 이벤트로 끝낸다.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            LogCrashed(logger, ex, generation.GenerationId);
            await TryShowFailureAsync(progress, "내부 오류로 요청을 처리하지 못했습니다.").ConfigureAwait(false);
            await FinishAsync(generation, emitter, GenerationState.Failed, FailureCodes.Internal, "내부 오류").ConfigureAwait(false);
        }
        finally
        {
            if (_running.TryRemove(generation.GenerationId, out var running))
            {
                running.Cts.Dispose();
            }

            _activeBySession.TryRemove(new KeyValuePair<string, string>(generation.SessionId, generation.GenerationId));
        }
    }

    private async Task<Intent> InferIntentAsync(GenerationRecord generation, ServiceScenarios scenarios, CancellationToken ct)
    {
        IntentResult result;
        try
        {
            result = await ui.InferIntentAsync(
                new IntentRequest(generation.RequestText, [.. _workflows.Keys], options.Locale), scenarios.Llm, ct).ConfigureAwait(false);
        }
        catch (ServiceCallException ex)
        {
            throw new WorkflowFailureException(FailureCodes.IntentFailed, "요청을 해석하지 못했습니다.", ex);
        }

        // 서비스 결과도 신뢰하지 않는다 (ARCHITECTURE §4 단계 6).
        var intent = result.Intent;
        if (!_workflows.ContainsKey(intent.Workflow))
        {
            throw new WorkflowFailureException(FailureCodes.IntentRejected, $"허용되지 않은 작업입니다: {intent.Workflow}");
        }

        if (string.IsNullOrWhiteSpace(intent.Query) || intent.Query.Length > 500 || intent.TopK is < 1 or > 50)
        {
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "해석된 검색 조건이 허용 범위를 벗어났습니다.");
        }

        return intent;
    }

    private async Task TryShowFailureAsync(ProgressSurface progress, string message)
    {
        try
        {
            await progress.UpdateAsync("failed", message, CancellationToken.None).ConfigureAwait(false);
        }
#pragma warning disable CA1031 // 오류 안내 표시는 최선 노력이다. 실패해도 generation.failed는 반드시 보낸다.
        catch (Exception ex)
#pragma warning restore CA1031
        {
            LogProgressFailed(logger, ex, progress.SurfaceId);
        }
    }

    private async Task FinishAsync(GenerationRecord generation, GenerationEmitter emitter, GenerationState state, string? code, string? message)
    {
        if (emitter.IsTerminated)
        {
            return;
        }

        await store.UpdateGenerationStateAsync(generation.GenerationId, state, code, CancellationToken.None).ConfigureAwait(false);
        var data = new JsonObject { ["generationId"] = generation.GenerationId };
        if (state == GenerationState.Failed)
        {
            data["code"] = code;
            data["message"] = message;
        }

        var type = state == GenerationState.Failed ? GenerationEventTypes.Failed : GenerationEventTypes.Cancelled;
        await emitter.EmitAsync(type, data, CancellationToken.None).ConfigureAwait(false);
    }

    internal static async Task SetStateAsync(
        IGenerationStore store, GenerationEmitter emitter, GenerationState state, string? detail, CancellationToken ct, JsonObject? output = null)
    {
        await store.UpdateGenerationStateAsync(emitter.GenerationId, state, null, ct).ConfigureAwait(false);
        var data = new JsonObject { ["generationId"] = emitter.GenerationId, ["state"] = StateName(state) };
        if (output is not null)
        {
            data["previousOutput"] = output;
        }

        if (detail is not null)
        {
            data["detail"] = detail;
        }

        await emitter.EmitAsync(GenerationEventTypes.State, data, ct).ConfigureAwait(false);
    }

    internal static async Task SendSurfaceAsync(
        IGenerationStore store, GenerationEmitter emitter, GenerationRecord generation, string surfaceId, JsonArray messages, CancellationToken ct)
    {
        var existing = await store.GetSurfaceAsync(generation.SessionId, surfaceId, ct).ConfigureAwait(false);
        var accumulated = existing?.Messages.DeepClone().AsArray() ?? [];
        foreach (var message in messages)
        {
            accumulated.Add(message?.DeepClone());
        }

        var revision = (existing?.Revision ?? 0) + 1;
        await store.SaveSurfaceAsync(new SurfaceSnapshot(generation.SessionId, surfaceId, generation.GenerationId, revision, accumulated), ct).ConfigureAwait(false);
        await emitter.EmitAsync(
            GenerationEventTypes.A2uiMessages,
            new JsonObject
            {
                ["generationId"] = generation.GenerationId,
                ["surfaceId"] = surfaceId,
                ["messages"] = messages.DeepClone(),
            },
            ct).ConfigureAwait(false);
    }

    public static string StateName(GenerationState state) => state.ToString().ToLowerInvariant();

    [LoggerMessage(Level = LogLevel.Warning, Message = "Generation {GenerationId} failed: {Code}")]
    private static partial void LogFailed(ILogger logger, Exception exception, string generationId, string code);

    [LoggerMessage(Level = LogLevel.Error, Message = "Generation {GenerationId} crashed")]
    private static partial void LogCrashed(ILogger logger, Exception exception, string generationId);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Failed to render failure progress for {SurfaceId}")]
    private static partial void LogProgressFailed(ILogger logger, Exception exception, string surfaceId);

    private sealed record Running(CancellationTokenSource Cts, Task Task);
}
