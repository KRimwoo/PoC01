using Harness.Infrastructure.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.Configure<ServiceEndpoints>(builder.Configuration.GetSection(ServiceEndpoints.SectionName));

var app = builder.Build();

// 단계 1: 생존 확인만 제공. 준비 상태(서비스 /v1/info 수집·정책 검증)는 단계 2에서 구현한다.
app.MapGet("/health/live", () => Results.Ok(new { status = "live" }));

await app.RunAsync().ConfigureAwait(false);

/// <summary>WebApplicationFactory 통합 테스트용 진입점 노출.</summary>
public partial class Program;
