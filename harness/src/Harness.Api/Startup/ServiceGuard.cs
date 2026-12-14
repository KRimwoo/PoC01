using System.Text.Json.Nodes;
using Harness.Core.Profiles;
using Harness.Infrastructure.Services;
using Microsoft.Extensions.Options;

namespace Harness.Api.Startup;

/// <summary>
/// 기동 가드: 두 서비스가 ready가 될 때까지 기다린 뒤 /v1/info를 수집하고 프로파일 정책을 검사한다.
/// 실패하면 예외로 호스트 기동을 중단한다 (0이 아닌 exit code).
/// </summary>
public sealed partial class ServiceGuard(
    ServiceInfoClient infoClient, IOptions<HarnessOptions> options, ServiceInfoSnapshot snapshot, ILogger<ServiceGuard> logger)
    : IHostedService
{
    public async Task StartAsync(CancellationToken cancellationToken)
    {
        var harness = options.Value;
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(harness.ServiceReadyTimeout);

        foreach (var name in new[] { ServiceInfoClient.A2uiClientName, ServiceInfoClient.SentrySearchClientName })
        {
            await WaitReadyAsync(name, timeout.Token).ConfigureAwait(false);
        }

        var a2ui = await infoClient.GetInfoAsync(ServiceInfoClient.A2uiClientName, timeout.Token).ConfigureAwait(false);
        var search = await infoClient.GetInfoAsync(ServiceInfoClient.SentrySearchClientName, timeout.Token).ConfigureAwait(false);
        var violations = ProfilePolicy.Check(harness.Profile!, harness.EgressPolicy!, a2ui, search);
        if (violations.Count > 0)
        {
            throw new InvalidOperationException("프로파일 정책 위반으로 기동을 중단한다:\n- " + string.Join("\n- ", violations));
        }

        snapshot.Set(a2ui, search);
        LogReady(logger, harness.Profile!, (string?)a2ui["llm"]?["provider"], (string?)search["provider"]);
    }

    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    private async Task WaitReadyAsync(string name, CancellationToken ct)
    {
        while (!await infoClient.IsReadyAsync(name, ct).ConfigureAwait(false))
        {
            try
            {
                await Task.Delay(TimeSpan.FromMilliseconds(500), ct).ConfigureAwait(false);
            }
            catch (OperationCanceledException ex)
            {
                throw new InvalidOperationException($"{name}가 제한 시간 안에 ready가 되지 않았다.", ex);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Harness ready: profile={Profile} llm={Llm} search={Search}")]
    private static partial void LogReady(ILogger logger, string profile, string? llm, string? search);
}

/// <summary>기동 시 수집한 서비스 정보. 수집 전에는 Harness가 ready가 아니다.</summary>
public sealed class ServiceInfoSnapshot
{
    private JsonObject? _a2ui;
    private JsonObject? _search;

    public bool IsReady => _a2ui is not null && _search is not null;

    public void Set(JsonObject a2ui, JsonObject search)
    {
        _a2ui = a2ui;
        _search = search;
    }

    public JsonObject ToJson() => new()
    {
        ["a2uiService"] = _a2ui?.DeepClone(),
        ["sentrysearchService"] = _search?.DeepClone(),
    };
}
