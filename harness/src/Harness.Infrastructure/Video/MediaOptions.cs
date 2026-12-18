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

    /// <summary>썸네일 추출에 쓰는 패키지 ffmpeg(imageio-ffmpeg) 절대 경로. 필수 (ADR-011).</summary>
    public string? FfmpegPath { get; set; }

    public string? VisualEvidenceFile { get; set; }

    public string? GyroIndexFile { get; set; }

    public string? MotionIndexFile { get; set; }

    public string? FlightIndexFile { get; set; }

    /// <summary>
    /// 영상 표시 제목 파일(JSON 객체 {sourceRef: 제목}, 선택). 데이터셋 메타데이터이므로 프로파일에서 지정한다.
    /// 없거나 제목이 없는 영상은 "영상 NN"으로 표시한다.
    /// </summary>
    public string? TitlesFile { get; set; }
}
