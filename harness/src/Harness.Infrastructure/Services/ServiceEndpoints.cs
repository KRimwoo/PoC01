namespace Harness.Infrastructure.Services;

/// <summary>
/// 외부 서비스 주소. 값은 설정(appsettings / 환경변수)으로만 받는다 (CLAUDE.md §6).
/// </summary>
public sealed class ServiceEndpoints
{
    public const string SectionName = "Services";

    public Uri? A2uiService { get; init; }

    public Uri? SentrySearchService { get; init; }
}
