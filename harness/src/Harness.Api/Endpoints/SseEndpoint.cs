using System.Globalization;
using System.Text;
using Harness.Core.Generations;

namespace Harness.Api.Endpoints;

/// <summary>
/// Generation 이벤트 SSE (CONTRACTS §1.2, ARCHITECTURE §6). Last-Event-ID 이후 이벤트를 저장소에서 재전송한 뒤 실시간 이벤트를 잇는다.
/// 누락을 막기 위해 구독을 먼저 시작하고, 재전송과 실시간 이벤트는 seq로 중복을 제거한다.
/// </summary>
internal static class SseEndpoint
{
    private static readonly TimeSpan HeartbeatInterval = TimeSpan.FromSeconds(15);

    public static async Task<IResult> StreamAsync(string generationId, HttpContext http, IGenerationStore store, LiveEventHub hub)
    {
        var ct = http.RequestAborted;
        var generation = await store.GetGenerationAsync(generationId, ct).ConfigureAwait(false);
        if (generation is null)
        {
            return ApiProblems.NotFound("Generation이 없다.");
        }

        var lastSeq = ParseLastSeq(http.Request.Headers["Last-Event-ID"].ToString(), generationId);
        using var subscription = hub.Subscribe(generationId);

        var response = http.Response;
        response.Headers.ContentType = "text/event-stream";
        response.Headers.CacheControl = "no-cache";
        response.Headers["X-Accel-Buffering"] = "no";
        await response.Body.FlushAsync(ct).ConfigureAwait(false);

        try
        {
            foreach (var stored in await store.GetEventsAsync(generationId, lastSeq, ct).ConfigureAwait(false))
            {
                await WriteAsync(response, stored, ct).ConfigureAwait(false);
                lastSeq = stored.Seq;
                if (GenerationEventTypes.IsTerminal(stored.Type))
                {
                    return Results.Empty;
                }
            }

            var current = await store.GetGenerationAsync(generationId, ct).ConfigureAwait(false);
            if (current is not null && GenerationStates.IsTerminal(current.State) && lastSeq > 0)
            {
                // 이미 종료 이벤트까지 받은 클라이언트의 재연결: 보낼 것이 없다.
                return Results.Empty;
            }

            var reader = subscription.Reader;
            while (true)
            {
                using var heartbeat = CancellationTokenSource.CreateLinkedTokenSource(ct);
                heartbeat.CancelAfter(HeartbeatInterval);
                bool hasData;
                try
                {
                    hasData = await reader.WaitToReadAsync(heartbeat.Token).ConfigureAwait(false);
                }
                catch (OperationCanceledException) when (!ct.IsCancellationRequested)
                {
                    await response.WriteAsync("event: heartbeat\ndata: {}\n\n", ct).ConfigureAwait(false);
                    await response.Body.FlushAsync(ct).ConfigureAwait(false);
                    continue;
                }

                if (!hasData)
                {
                    return Results.Empty;
                }

                while (reader.TryRead(out var live))
                {
                    if (live.Seq <= lastSeq)
                    {
                        continue;
                    }

                    await WriteAsync(response, live, ct).ConfigureAwait(false);
                    lastSeq = live.Seq;
                    if (GenerationEventTypes.IsTerminal(live.Type))
                    {
                        return Results.Empty;
                    }
                }
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            return Results.Empty;
        }
    }

    internal static long ParseLastSeq(string header, string generationId)
    {
        var separator = header.LastIndexOf(':');
        if (separator <= 0 || header[..separator] != generationId)
        {
            return 0;
        }

        return long.TryParse(header[(separator + 1)..], NumberStyles.None, CultureInfo.InvariantCulture, out var seq) ? seq : 0;
    }

    private static async Task WriteAsync(HttpResponse response, GenerationEvent generationEvent, CancellationToken ct)
    {
        var builder = new StringBuilder()
            .Append("id: ").Append(generationEvent.EventId).Append('\n')
            .Append("event: ").Append(generationEvent.Type).Append('\n')
            .Append("data: ").Append(generationEvent.Data.ToJsonString()).Append("\n\n");
        await response.WriteAsync(builder.ToString(), ct).ConfigureAwait(false);
        await response.Body.FlushAsync(ct).ConfigureAwait(false);
    }
}
