using System.Text.Json.Nodes;
using Harness.Core.Generations;
using Harness.Core.Services;

namespace Harness.Core.Workflows;

/// <summary>Progress Surface. 메시지는 a2ui-service가 고정 템플릿으로 만들고 Harness는 전달만 한다.</summary>
public sealed class ProgressSurface(
    string surfaceId,
    GenerationRecord generation,
    IGenerationStore store,
    GenerationEmitter emitter,
    IUiService ui)
{
    public string SurfaceId { get; } = surfaceId;

    public async Task UpdateAsync(string stage, string message, CancellationToken ct)
    {
        var snapshot = await store.GetSurfaceAsync(generation.SessionId, SurfaceId, ct).ConfigureAwait(false);
        var prior = snapshot?.Messages.DeepClone().AsArray() ?? [];
        var request = new ProgressRequest(SurfaceId, stage, message, generation.RendererCapabilities, prior);
        var messages = await ui.BuildProgressAsync(request, ct).ConfigureAwait(false);
        await GenerationPipeline.SendSurfaceAsync(store, emitter, generation, SurfaceId, messages, ct).ConfigureAwait(false);
    }
}
