using System.Text.Json.Nodes;
using Harness.Core.Generations;
using Harness.Core.Services;

namespace Harness.Core.Workflows;

public sealed class WorkflowContext(
    GenerationRecord generation,
    Intent intent,
    ServiceScenarios scenarios,
    GenerationEmitter emitter,
    IGenerationStore store,
    IUiService ui,
    ProgressSurface progress)
{
    public GenerationRecord Generation { get; } = generation;

    public Intent Intent { get; } = intent;

    public ServiceScenarios Scenarios { get; } = scenarios;

    public IUiService Ui { get; } = ui;

    public ProgressSurface Progress { get; } = progress;

    public Task<SurfaceSnapshot?> PreviousResultAsync(CancellationToken ct) =>
        store.PreviousResultAsync(Generation.SessionId, ct);

    public string SurfaceIdFor(string prefix) => $"{prefix}-{Generation.GenerationId}";

    public Task SetStateAsync(GenerationState state, string? detail, CancellationToken ct, JsonObject? output = null) =>
        GenerationPipeline.SetStateAsync(store, emitter, state, detail, ct, output);

    /// <summary>검증된 메시지를 Surface 스냅샷에 누적하고 a2ui.messages로 전송한다.</summary>
    public Task SendSurfaceAsync(string surfaceId, JsonArray messages, CancellationToken ct) =>
        GenerationPipeline.SendSurfaceAsync(store, emitter, Generation, surfaceId, messages, ct);
}
