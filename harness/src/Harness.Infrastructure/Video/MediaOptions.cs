namespace Harness.Infrastructure.Video;

public sealed class MediaOptions
{
    public const string SectionName = "Media";

    /// <summary>원본 영상 루트(읽기 전용). sentrysearch-service·수집 도구의 원본 루트와 같다.</summary>
    public string? VideoRoot { get; set; }

    /// <summary>수집 작업 디렉터리(재생본·인덱스용 사본).</summary>
    public string? WorkRoot { get; set; }

    /// <summary>수집 결과 media-manifest.json 경로 (ADR-009).</summary>
    public string? ManifestPath { get; set; }
}
