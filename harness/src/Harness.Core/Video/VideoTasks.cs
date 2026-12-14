namespace Harness.Core.Video;

/// <summary>
/// 영상 검색 특화 업무 식별자. 공통 플랫폼 코드(Harness.Core.Video 밖)는 이 네임스페이스에 의존하지 않는다.
/// </summary>
public static class VideoTasks
{
    // const가 아닌 static readonly: const는 사용처에 값이 인라인되어 NetArchTest가 의존을 볼 수 없다.
    public static readonly string Search = "video.search.v1";
}
