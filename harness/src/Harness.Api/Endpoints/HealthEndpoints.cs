using Harness.Core.Video;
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
        app.MapGet("/api/info", (ServiceInfoSnapshot snapshot, IOptions<HarnessOptions> options, VideoWorkflowOptions workflow) =>
        {
            var body = snapshot.ToJson();
            body["profile"] = options.Value.Profile;
            body["egressPolicy"] = options.Value.EgressPolicy;
            // Renderer가 기능을 프로파일 이름이 아니라 실제 설정으로 판단하도록 결과 화면 생성 방식을 알린다.
            body["composeStrategy"] = workflow.ComposeStrategy;
            return Results.Text(body.ToJsonString(), "application/json");
        })
        .WithName("Info");
    }
}
