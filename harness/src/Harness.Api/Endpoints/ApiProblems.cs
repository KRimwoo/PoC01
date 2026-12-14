namespace Harness.Api.Endpoints;

/// <summary>RFC 9457 Problem Details + code 확장 (CONTRACTS 공통 규칙).</summary>
internal static class ApiProblems
{
    public static IResult Create(int status, string code, string detail) =>
        Results.Problem(
            statusCode: status,
            title: code,
            detail: detail,
            type: $"urn:harness:error:{code.ToLowerInvariant()}",
            extensions: new Dictionary<string, object?> { ["code"] = code });

    public static IResult BadRequest(string detail) => Create(StatusCodes.Status400BadRequest, "INVALID_REQUEST", detail);

    public static IResult NotFound(string what) => Create(StatusCodes.Status404NotFound, "NOT_FOUND", what);
}
