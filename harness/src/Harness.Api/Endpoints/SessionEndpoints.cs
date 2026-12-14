using Harness.Api.Startup;
using Harness.Core.Generations;
using Harness.Core.Sessions;
using Microsoft.Extensions.Options;

namespace Harness.Api.Endpoints;

internal static class SessionEndpoints
{
    public static void Map(WebApplication app)
    {
        app.MapPost("/api/sessions", async (IGenerationStore store, IOptions<HarnessOptions> options, TimeProvider clock, CancellationToken ct) =>
        {
            var session = new SessionRecord(Ids.NewSessionId(), clock.GetUtcNow(), options.Value.Profile!);
            await store.CreateSessionAsync(session, ct).ConfigureAwait(false);
            return TypedResults.Created($"/api/sessions/{session.SessionId}", new SessionCreated(session.SessionId));
        })
        .WithName("CreateSession")
        .Produces<SessionCreated>(StatusCodes.Status201Created);
    }
}
