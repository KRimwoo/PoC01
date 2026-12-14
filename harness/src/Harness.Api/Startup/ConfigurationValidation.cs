using Harness.Core.Profiles;
using Harness.Core.Video;
using Harness.Infrastructure.Services;
using Harness.Infrastructure.Storage;
using Harness.Infrastructure.Video;
using Microsoft.Extensions.Options;

namespace Harness.Api.Startup;

/// <summary>
/// 필수 설정 검증. 누락·잘못된 값은 기동 실패다. 기본값·자동 대체 없음 (CLAUDE.md §3.1, §6).
/// ValidateOnStart로 등록해 호스트 시작 시 검사한다.
/// </summary>
internal static class ConfigurationValidation
{
    public static void AddValidatedOptions(this IServiceCollection services, IConfiguration configuration)
    {
        services.AddOptions<HarnessOptions>().Bind(configuration.GetSection(HarnessOptions.SectionName))
            .Validate(o => ProfilePolicy.Profiles.Contains(o.Profile ?? ""), "Harness:Profile (mock | local-ai | gpu) 설정이 필요하다.")
            .Validate(o => ProfilePolicy.EgressPolicies.Contains(o.EgressPolicy ?? ""), "Harness:EgressPolicy (local-only | allowlist | public) 설정이 필요하다.")
            .ValidateOnStart();
        services.AddOptions<ServiceEndpoints>().Bind(configuration.GetSection(ServiceEndpoints.SectionName))
            .Validate(o => o.A2uiService is { IsAbsoluteUri: true }, "Services:A2uiService 설정이 필요하다.")
            .Validate(o => o.SentrySearchService is { IsAbsoluteUri: true }, "Services:SentrySearchService 설정이 필요하다.")
            .ValidateOnStart();
        services.AddOptions<StorageOptions>().Bind(configuration.GetSection(StorageOptions.SectionName))
            .Validate(o => !string.IsNullOrWhiteSpace(o.DatabasePath), "Storage:DatabasePath 설정이 필요하다.")
            .ValidateOnStart();
        services.AddOptions<MediaOptions>().Bind(configuration.GetSection(MediaOptions.SectionName))
            .Validate(o => !string.IsNullOrWhiteSpace(o.VideoRoot), "Media:VideoRoot 설정이 필요하다.")
            .Validate(o => !string.IsNullOrWhiteSpace(o.WorkRoot), "Media:WorkRoot 설정이 필요하다.")
            .Validate(o => !string.IsNullOrWhiteSpace(o.ManifestPath), "Media:ManifestPath 설정이 필요하다.")
            .ValidateOnStart();
        services.AddOptions<VideoWorkflowOptions>().Bind(configuration.GetSection(VideoWorkflowOptions.SectionName))
            .Validate(o => VideoWorkflowOptions.ComposeStrategies.Contains(o.ComposeStrategy ?? ""), "VideoWorkflow:ComposeStrategy (baseline | fallback_only) 설정이 필요하다.")
            .Validate(o => o.MaxComposeAttempts is >= 1 and <= 5, "VideoWorkflow:MaxComposeAttempts는 1~5여야 한다.")
            .ValidateOnStart();
    }

    /// <summary>상대 경로 호출을 위해 base 주소는 '/'로 끝나게 맞춘다.</summary>
    public static Uri WithTrailingSlash(Uri uri) => uri.AbsoluteUri.EndsWith('/') ? uri : new Uri(uri.AbsoluteUri + "/");

    public static ServiceEndpoints Endpoints(IServiceProvider sp) => sp.GetRequiredService<IOptions<ServiceEndpoints>>().Value;
}
