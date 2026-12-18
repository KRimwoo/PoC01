namespace Harness.Core.Video;

/// <summary>
/// 수집(ingest)된 영상 목록 (ADR-009). 원본(sourceRef)마다 브라우저 재생 후보를 가진다.
/// 원천: sentrysearch-service의 수집 도구가 만든 media-manifest.json (contracts/media-manifest.schema.json).
/// </summary>
public interface IMediaCatalog
{
    MediaEntry? Find(string sourceRef);
}

/// <param name="DurationSec">0초 시작으로 맞춘 시간축의 길이.</param>
/// <param name="Playback">재생 후보. 순서대로 브라우저가 시도한다.</param>
public sealed record MediaEntry(string SourceRef, double DurationSec, IReadOnlyList<PlaybackVariant> Playback)
{
    public string Title { get; init; } = "영상";
}

/// <param name="Root">"source"(원본 루트) 또는 "work"(수집 작업 디렉터리).</param>
public sealed record PlaybackVariant(string Root, string Ref, string MimeType, string Role);

public static class VideoFailureCodes
{
    /// <summary>검색 결과의 영상이 수집되지 않아 재생할 수 없다. 인덱스와 수집 결과가 어긋난 설정 오류다.</summary>
    public static readonly string MediaNotPrepared = "MEDIA_NOT_PREPARED";

    /// <summary>결과 화면(기본 화면 포함)이 UC01 화면 계약(VideoTaskContract)을 통과하지 못했다.</summary>
    public static readonly string UiContractInvalid = "UI_CONTRACT_INVALID";
}
