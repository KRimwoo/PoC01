using System.Text.Json.Serialization;
using Harness.Api.Endpoints;
using Harness.Api.Startup;
using Harness.Core.Actions;
using Harness.Core.Generations;
using Harness.Core.Services;
using Harness.Core.Video;
using Harness.Core.Workflows;
using Harness.Infrastructure.Services;
using Harness.Infrastructure.Storage;
using Harness.Infrastructure.Video;
using Microsoft.Extensions.Options;

var builder = WebApplication.CreateBuilder(args);
var configuration = builder.Configuration;

builder.Services.AddValidatedOptions(configuration);
builder.Services.Configure<GenerationOptions>(configuration.GetSection(GenerationOptions.SectionName));
builder.Services.Configure<VideoWorkflowOptions>(configuration.GetSection(VideoWorkflowOptions.SectionName));
builder.Services.ConfigureHttpJsonOptions(o =>
{
    o.SerializerOptions.UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow;
    o.SerializerOptions.RespectNullableAnnotations = true;
    o.SerializerOptions.RespectRequiredConstructorParameters = true;
});
builder.Services.AddProblemDetails(o => o.CustomizeProblemDetails = c =>
{
    // 모든 오류 응답에 code를 둔다 (CONTRACTS 공통 규칙). 예외 상세는 응답에 넣지 않는다.
    if (!c.ProblemDetails.Extensions.ContainsKey("code"))
    {
        c.ProblemDetails.Extensions["code"] = c.ProblemDetails.Status switch
        {
            StatusCodes.Status400BadRequest => "INVALID_REQUEST",
            StatusCodes.Status404NotFound => "NOT_FOUND",
            StatusCodes.Status405MethodNotAllowed => "METHOD_NOT_ALLOWED",
            _ => "INTERNAL_ERROR",
        };
    }

    c.ProblemDetails.Extensions["traceId"] = c.HttpContext.TraceIdentifier;
});
builder.Services.AddOpenApi();
builder.Services.AddSingleton(TimeProvider.System);

// 저장소
builder.Services.AddSingleton(sp => new SqliteDatabase(sp.GetRequiredService<IOptions<StorageOptions>>().Value.DatabasePath!));
builder.Services.AddSingleton<SqliteGenerationStore>();
builder.Services.AddSingleton<IGenerationStore>(sp => sp.GetRequiredService<SqliteGenerationStore>());
builder.Services.AddSingleton<IMatchRefStore, SqliteMatchRefStore>();
builder.Services.AddSingleton(sp =>
{
    var media = sp.GetRequiredService<IOptions<MediaOptions>>().Value;
    return new MediaManifestCatalog(media.ManifestPath!, media.VideoRoot!, media.WorkRoot!);
});
builder.Services.AddSingleton<IMediaCatalog>(sp => sp.GetRequiredService<MediaManifestCatalog>());
builder.Services.AddHostedService<MediaCatalogGuard>();

// 서비스 클라이언트
builder.Services.AddHttpClient<IUiService, A2uiServiceClient>((sp, c) =>
{
    var e = ConfigurationValidation.Endpoints(sp);
    c.BaseAddress = ConfigurationValidation.WithTrailingSlash(e.A2uiService!);
    c.Timeout = e.A2uiTimeout;
});
builder.Services.AddHttpClient<IVideoSearchService, SentrySearchServiceClient>((sp, c) =>
{
    var e = ConfigurationValidation.Endpoints(sp);
    c.BaseAddress = ConfigurationValidation.WithTrailingSlash(e.SentrySearchService!);
    c.Timeout = e.SentrySearchTimeout;
});
builder.Services.AddHttpClient(ServiceInfoClient.A2uiClientName, (sp, c) =>
    c.BaseAddress = ConfigurationValidation.WithTrailingSlash(ConfigurationValidation.Endpoints(sp).A2uiService!));
builder.Services.AddHttpClient(ServiceInfoClient.SentrySearchClientName, (sp, c) =>
    c.BaseAddress = ConfigurationValidation.WithTrailingSlash(ConfigurationValidation.Endpoints(sp).SentrySearchService!));
builder.Services.AddSingleton<ServiceInfoClient>();
builder.Services.AddSingleton<ServiceInfoSnapshot>();
builder.Services.AddHostedService<ServiceGuard>();

// Generation 파이프라인과 업무 등록. 영상 특화 요소는 여기(조립 지점)에서만 공통 코드에 연결한다.
builder.Services.AddSingleton<LiveEventHub>();
builder.Services.AddSingleton(sp => sp.GetRequiredService<IOptions<GenerationOptions>>().Value);
builder.Services.AddSingleton(sp => sp.GetRequiredService<IOptions<VideoWorkflowOptions>>().Value);
builder.Services.AddSingleton<IWorkflow, VideoSearchWorkflow>();
builder.Services.AddSingleton<IActionHandler, RefineSearchAction>();
builder.Services.AddSingleton<GenerationPipeline>();

var app = builder.Build();

app.UseExceptionHandler(new ExceptionHandlerOptions
{
    // 요청 본문 형식 오류(알 수 없는 필드·필수 필드 누락 포함)는 400이다.
    StatusCodeSelector = ex => ex is BadHttpRequestException bad ? bad.StatusCode : StatusCodes.Status500InternalServerError,
});
app.UseStatusCodePages();
app.MapOpenApi();

HealthEndpoints.Map(app);
SessionEndpoints.Map(app);
GenerationEndpoints.Map(app);
ActionEndpoints.Map(app);
MediaEndpoints.Map(app);

await app.RunAsync().ConfigureAwait(false);

/// <summary>WebApplicationFactory 통합 테스트용 진입점 노출.</summary>
public partial class Program;
