using System.Text.Json.Nodes;

namespace Harness.Core.Generations;

/// <summary>
/// 한 Generation의 이벤트를 seq 순서대로 저장하고 전송한다. 종료 이벤트 이후에는 어떤 이벤트도 보내지 않는다.
/// Generation당 하나의 작업 흐름에서만 사용한다(단일 writer).
/// </summary>
public sealed class GenerationEmitter(string generationId, IGenerationStore store, LiveEventHub hub, TimeProvider clock)
{
    private readonly long _start = clock.GetTimestamp();
    private long _seq;
    private bool _terminated;

    public string GenerationId { get; } = generationId;

    public bool IsTerminated => _terminated;

    public async Task EmitAsync(string type, JsonObject data, CancellationToken ct)
    {
        if (_terminated)
        {
            throw new InvalidOperationException($"Generation {GenerationId}은 이미 종료되었다.");
        }

        if (type == GenerationEventTypes.State || GenerationEventTypes.IsTerminal(type))
        {
            data["elapsedMs"] = (long)clock.GetElapsedTime(_start).TotalMilliseconds;
        }

        var generationEvent = new GenerationEvent(GenerationId, ++_seq, type, data, clock.GetUtcNow());
        await store.AppendEventAsync(generationEvent, ct).ConfigureAwait(false);
        _terminated = GenerationEventTypes.IsTerminal(type);
        hub.Publish(generationEvent);
    }
}
