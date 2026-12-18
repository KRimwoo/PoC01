using System.Text.Json;

namespace Harness.Infrastructure.Video;

public sealed record VisualEvidence(string ReferenceTitle, int Width, int Height, double Fps,
    int FirstFrame, int PeakFrame, int[] Counts, int[] Cells);

/// <summary>Precomputed differences between explicitly paired playback files, never search scores.</summary>
public sealed class VisualEvidenceIndex
{
    private static readonly JsonSerializerOptions Options = new() { RespectRequiredConstructorParameters = true, RespectNullableAnnotations = true };
    private sealed record Pair(string Reference, string Playback, long Bytes, int Width, int Height,
        double Fps, int[][] Frames);
    private readonly Dictionary<string, (Pair Pair, string Title)> _entries = new(StringComparer.Ordinal);

    public VisualEvidenceIndex(string? path, MediaManifestCatalog catalog)
    {
        if (path is null) return;
        var pairs = JsonSerializer.Deserialize<Dictionary<string, Pair>>(File.ReadAllText(path),
            Options)
            ?? throw new InvalidDataException("영상 비교 자료 오류");
        foreach (var (key, pair) in pairs)
        {
            if (pair is null || key == pair.Reference || catalog.Find(key) is not { } entry ||
                catalog.Find(pair.Reference) is not { } reference || pair.Playback != entry.Playback[0].Ref ||
                catalog.Resolve(entry.Playback[0]) is not { } file || new FileInfo(file.FullPath).Length != pair.Bytes ||
                pair.Width <= 0 || pair.Height <= 0 || pair.Fps is <= 0 or > 240 || pair.Frames.Length == 0 ||
                Math.Abs(entry.DurationSec * pair.Fps - pair.Frames.Length) > 1 ||
                Math.Abs(reference.DurationSec * pair.Fps - pair.Frames.Length) > 1 ||
                pair.Frames.Any(row => row is null || row.Any(n => n is < 0 or >= 1520) || row.Distinct().Count() != row.Length))
                throw new InvalidDataException("영상과 비교 자료가 일치하지 않습니다.");
            _entries.Add(key, (pair, reference.Title));
        }
    }

    public VisualEvidence? Find(string source, double start, double end)
    {
        if (!_entries.TryGetValue(source, out var value)) return null;
        var (pair, title) = value;
        var first = Math.Max(0, (int)Math.Ceiling(start * pair.Fps));
        var stop = Math.Min(pair.Frames.Length, (int)Math.Ceiling(end * pair.Fps));
        if (stop <= first) return null;
        var counts = pair.Frames[first..stop].Select(row => row.Length).ToArray();
        var peak = first + Array.IndexOf(counts, counts.Max());
        return new(title, pair.Width, pair.Height, pair.Fps, first, peak, counts, pair.Frames[peak]);
    }
}
