namespace Harness.Infrastructure.Video;

public sealed class MediaOptions
{
    public const string SectionName = "Media";

    /// <summary>영상 루트. sentrysearch-service의 videoRoot와 같은 디렉터리여야 한다.</summary>
    public string? VideoRoot { get; set; }
}
