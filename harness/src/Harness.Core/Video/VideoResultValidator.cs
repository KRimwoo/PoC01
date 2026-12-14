using Harness.Core.Generations;

namespace Harness.Core.Video;

/// <summary>
/// 검색 응답 검증 (ARCHITECTURE §4 단계 10). 하나라도 위반하면 응답 전체를 거부한다(임의 보정·제외 금지).
/// </summary>
public static class VideoResultValidator
{
    public static void Validate(VideoSearchResponse response, int topK)
    {
        if (response.Results.Count > topK)
        {
            throw Invalid($"요청한 topK({topK})보다 많은 결과({response.Results.Count})가 왔다.");
        }

        foreach (var hit in response.Results)
        {
            if (!double.IsFinite(hit.StartSec) || !double.IsFinite(hit.EndSec) || hit.StartSec < 0 || hit.EndSec <= hit.StartSec)
            {
                throw Invalid($"시간 구간이 잘못되었다: {hit.StartSec}..{hit.EndSec}");
            }

            if (!double.IsFinite(hit.Score))
            {
                throw Invalid("점수가 유한한 수가 아니다.");
            }

            if (!IsSafeRelativePath(hit.SourceRef))
            {
                throw Invalid("허용 루트 밖이거나 형식이 잘못된 sourceRef가 있다.");
            }
        }
    }

    /// <summary>POSIX 상대 경로이며 상위 디렉터리 이동·절대 경로·빈 구간이 없어야 한다.</summary>
    public static bool IsSafeRelativePath(string sourceRef)
    {
        if (string.IsNullOrEmpty(sourceRef) || sourceRef.Length > 1024 || sourceRef.Contains('\\', StringComparison.Ordinal)
            || sourceRef.Contains('\0', StringComparison.Ordinal) || sourceRef.StartsWith('/') || sourceRef.Contains(':', StringComparison.Ordinal))
        {
            return false;
        }

        return sourceRef.Split('/').All(segment => segment.Length > 0 && segment != "." && segment != "..");
    }

    private static WorkflowFailureException Invalid(string message) =>
        new(FailureCodes.SearchResponseInvalid, "검색 서비스 응답이 올바르지 않습니다: " + message);
}
