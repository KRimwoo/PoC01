using System.Text.Json;
using Harness.Infrastructure.Video;
using Harness.Tests.Support;

namespace Harness.Tests;

public class VisualEvidenceTests
{
    [Fact]
    public void Only_matching_source_and_half_open_interval_are_returned()
    {
        using var f = new HarnessFactory();
        var path = Path.Combine(f.WorkRoot, "evidence.json");
        const string source = "public/a.webm";
        const string reference = "public/b.webm";
        File.WriteAllText(f.ManifestPath, TestManifest.Json(
            TestManifest.Item(source, 4, ("source", source, "video/webm", "original")),
            TestManifest.Item(reference, 4, ("source", reference, "video/webm", "original"))));
        var catalog = new MediaManifestCatalog(f.ManifestPath, f.VideoRoot, f.WorkRoot);
        int[][] frames = [[5, 6, 7], [], [3], [8, 9]];
        var pair = new
        {
            Reference = reference,
            Playback = source,
            Bytes = f.VideoBytes.Length,
            Width = 320,
            Height = 240,
            Fps = 1,
            Frames = frames
        };
        File.WriteAllText(path, JsonSerializer.Serialize(new Dictionary<string, object> { [source] = pair }));
        var index = new VisualEvidenceIndex(path, catalog);
        Assert.Null(index.Find(reference, 1, 3));
        var result = Assert.IsType<VisualEvidence>(index.Find(source, 1, 3));
        Assert.Equal(2, result.PeakFrame);
        Assert.Equal([0, 1], result.Counts);
        Assert.Equal([3], result.Cells);
        Assert.Empty(index.Find(source, 1, 2)!.Cells);
    }
}
