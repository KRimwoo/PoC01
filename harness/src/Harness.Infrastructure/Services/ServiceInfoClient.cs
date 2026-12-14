using System.Net.Http.Json;
using System.Text.Json.Nodes;

namespace Harness.Infrastructure.Services;

/// <summary>기동 시 서비스 준비 상태와 /v1/info를 수집한다 (ARCHITECTURE §10.4).</summary>
public sealed class ServiceInfoClient(IHttpClientFactory factory)
{
    public static readonly string A2uiClientName = "a2ui-service";
    public static readonly string SentrySearchClientName = "sentrysearch-service";

    public async Task<bool> IsReadyAsync(string clientName, CancellationToken ct)
    {
        try
        {
            using var response = await factory.CreateClient(clientName).GetAsync(new Uri("health/ready", UriKind.Relative), ct).ConfigureAwait(false);
            return response.IsSuccessStatusCode;
        }
        catch (HttpRequestException)
        {
            return false;
        }
        catch (TaskCanceledException) when (!ct.IsCancellationRequested)
        {
            return false;
        }
    }

    public async Task<JsonObject> GetInfoAsync(string clientName, CancellationToken ct)
    {
        var info = await factory.CreateClient(clientName).GetFromJsonAsync<JsonObject>(new Uri("v1/info", UriKind.Relative), ct).ConfigureAwait(false);
        return info ?? throw new InvalidOperationException($"{clientName} /v1/info 응답이 비어 있다.");
    }
}
