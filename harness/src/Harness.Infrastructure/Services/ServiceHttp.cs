using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;
using Harness.Core.Services;

namespace Harness.Infrastructure.Services;

/// <summary>
/// 서비스 HTTP 호출 공통 처리. 응답은 엄격하게 역직렬화한다: 필수 필드 누락·알 수 없는 필드·null 위반은 InvalidResponse.
/// </summary>
public static class ServiceHttp
{
    public static readonly string ScenarioHeader = "X-Mock-Scenario";

    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        RespectNullableAnnotations = true,
        RespectRequiredConstructorParameters = true,
        DefaultIgnoreCondition = JsonIgnoreCondition.Never,
    };

    public static async Task<TResponse> SendAsync<TResponse>(
        HttpClient client, string service, HttpMethod method, string path, object? body, string? scenario, CancellationToken ct)
        where TResponse : class
    {
        using var request = new HttpRequestMessage(method, path);
        if (body is not null)
        {
            request.Content = JsonContent.Create(body, body.GetType(), options: Json);
        }

        if (scenario is not null)
        {
            request.Headers.Add(ScenarioHeader, scenario);
        }

        HttpResponseMessage response;
        try
        {
            response = await client.SendAsync(request, ct).ConfigureAwait(false);
        }
        catch (TaskCanceledException ex) when (!ct.IsCancellationRequested)
        {
            throw new ServiceCallException(service, ServiceFailureKind.Timeout, $"{service} {path} 응답 시간 초과", inner: ex);
        }
        catch (HttpRequestException ex)
        {
            throw new ServiceCallException(service, ServiceFailureKind.Unavailable, $"{service} {path} 연결 실패", inner: ex);
        }

        using (response)
        {
            if (!response.IsSuccessStatusCode)
            {
                var (code, detail) = await ReadProblemAsync(response, ct).ConfigureAwait(false);
                throw new ServiceCallException(
                    service, ServiceFailureKind.ErrorResponse, $"{service} {path} 오류 {(int)response.StatusCode}: {detail}", (int)response.StatusCode, code);
            }

            try
            {
                var value = await response.Content.ReadFromJsonAsync<TResponse>(Json, ct).ConfigureAwait(false);
                return value ?? throw new JsonException("빈 응답");
            }
            catch (JsonException ex)
            {
                throw new ServiceCallException(service, ServiceFailureKind.InvalidResponse, $"{service} {path} 응답이 계약과 다르다: {ex.Message}", inner: ex);
            }
        }
    }

    private static async Task<(string? Code, string Detail)> ReadProblemAsync(HttpResponseMessage response, CancellationToken ct)
    {
        try
        {
            var problem = await response.Content.ReadFromJsonAsync<JsonObject>(ct).ConfigureAwait(false);
            return ((string?)problem?["code"], (string?)problem?["detail"] ?? response.ReasonPhrase ?? "");
        }
        catch (JsonException)
        {
            return (null, response.ReasonPhrase ?? "");
        }
    }

    /// <summary>배열의 모든 원소가 JSON 객체인지 확인한다 (A2UI 메시지 목록).</summary>
    public static JsonArray RequireObjectArray(JsonArray array, string service, string field)
    {
        if (array.Any(node => node is not JsonObject))
        {
            throw new ServiceCallException(service, ServiceFailureKind.InvalidResponse, $"{service}: {field}의 원소가 객체가 아니다.");
        }

        return array;
    }
}
