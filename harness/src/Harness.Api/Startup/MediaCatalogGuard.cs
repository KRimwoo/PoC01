using Harness.Infrastructure.Video;

namespace Harness.Api.Startup;

/// <summary>기동 시 수집 manifest를 읽고 검증한다. 실패하면 호스트 기동을 중단한다 (ADR-009, fail-fast).</summary>
public sealed partial class MediaCatalogGuard(IServiceProvider services, ILogger<MediaCatalogGuard> logger) : IHostedService
{
    public Task StartAsync(CancellationToken cancellationToken)
    {
        var catalog = services.GetRequiredService<MediaManifestCatalog>();
        LogLoaded(logger, catalog.Count);
        return Task.CompletedTask;
    }

    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    [LoggerMessage(Level = LogLevel.Information, Message = "수집 manifest 로드: 영상 {Count}건")]
    private static partial void LogLoaded(ILogger logger, int count);
}
