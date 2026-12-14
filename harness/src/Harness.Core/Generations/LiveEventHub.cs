using System.Collections.Concurrent;
using System.Threading.Channels;

namespace Harness.Core.Generations;

/// <summary>진행 중인 Generation 이벤트를 SSE 구독자에게 전달한다. 재전송 원천은 저장소다.</summary>
public sealed class LiveEventHub
{
    private readonly ConcurrentDictionary<string, ConcurrentDictionary<Guid, Channel<GenerationEvent>>> _subscribers = new();

    public Subscription Subscribe(string generationId)
    {
        var channel = Channel.CreateUnbounded<GenerationEvent>(new UnboundedChannelOptions { SingleReader = true });
        var id = Guid.NewGuid();
        _subscribers.GetOrAdd(generationId, _ => new()).TryAdd(id, channel);
        return new Subscription(channel.Reader, () =>
        {
            if (_subscribers.TryGetValue(generationId, out var map))
            {
                map.TryRemove(id, out _);
            }
        });
    }

    public void Publish(GenerationEvent generationEvent)
    {
        if (!_subscribers.TryGetValue(generationEvent.GenerationId, out var map))
        {
            return;
        }

        foreach (var channel in map.Values)
        {
            channel.Writer.TryWrite(generationEvent);
            if (GenerationEventTypes.IsTerminal(generationEvent.Type))
            {
                channel.Writer.TryComplete();
            }
        }
    }

    public sealed class Subscription(ChannelReader<GenerationEvent> reader, Action unsubscribe) : IDisposable
    {
        public ChannelReader<GenerationEvent> Reader { get; } = reader;

        public void Dispose() => unsubscribe();
    }
}
