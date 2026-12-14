using Harness.Api.Startup;
using Microsoft.Extensions.Options;

namespace Harness.Api.Endpoints;

internal static class HealthEndpoints
{
    public static void Map(WebApplication app)
    {
        app.MapGet("/health/live", () => Results.Ok(new { status = "live" })).WithName("Live");

        app.MapGet("/health/ready", (ServiceInfoSnapshot snapshot) =>
            snapshot.IsReady ? Results.Ok(new { status = "ready" }) : Results.Json(new { status = "not_ready" }, statusCode: 503))
            .WithName("Ready");

        // 실행환경 정보 (benchmark run-manifest·Debug Inspector 원천, BENCHMARK §2). 비밀값은 서비스가 이미 제외했다.
        app.MapGet("/api/info", (ServiceInfoSnapshot snapshot, IOptions<HarnessOptions> options) =>
        {
            var body = snapshot.ToJson();
            body["profile"] = options.Value.Profile;
            body["egressPolicy"] = options.Value.EgressPolicy;
            return Results.Text(body.ToJsonString(), "application/json");
        })
        .WithName("Info");
    }
}
