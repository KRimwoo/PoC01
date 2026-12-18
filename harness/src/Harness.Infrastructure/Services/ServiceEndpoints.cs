namespace Harness.Infrastructure.Services;

/// <summary>
/// 외부 서비스 주소와 timeout. 값은 설정(appsettings / 환경변수)으로만 받는다 (CLAUDE.md §6).
/// </summary>
public sealed class ServiceEndpoints
{
    public const string SectionName = "Services";

    public Uri? A2uiService { get; init; }

    public Uri? SentrySearchService { get; init; }

    public Uri? DetailSearchService { get; init; }

    public TimeSpan A2uiTimeout { get; init; } = TimeSpan.FromSeconds(180);

    public TimeSpan SentrySearchTimeout { get; init; } = TimeSpan.FromSeconds(60);
}
