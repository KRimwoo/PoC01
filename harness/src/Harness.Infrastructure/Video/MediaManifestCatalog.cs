using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Harness.Core.Video;

namespace Harness.Infrastructure.Video;

/// <summary>
/// media-manifest.json(contracts/media-manifest.schema.json)을 읽어 재생 후보를 제공한다 (ADR-009).
/// 생성 시 전체를 검증한다: 형식 위반, 안전하지 않은 경로, 루트 밖·없는 파일이 하나라도 있으면 예외(기동 실패).
/// </summary>
public sealed class MediaManifestCatalog : IMediaCatalog
{
    public static readonly int SupportedVersion = 1;
    private static readonly string[] Roles = ["original", "proxy"];

    private static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow,
        RespectNullableAnnotations = true,
        RespectRequiredConstructorParameters = true,
    };

    private readonly Dictionary<string, string> _previews = new(StringComparer.Ordinal);
    private readonly Dictionary<string, MediaEntry> _entries;
    private readonly Dictionary<string, VideoFileResolver> _roots;

    public MediaManifestCatalog(string manifestPath, string sourceRoot, string workRoot, IReadOnlyDictionary<string, string>? titles = null)
    {
        _roots = new(StringComparer.Ordinal)
        {
            ["source"] = new VideoFileResolver(sourceRoot),
            ["work"] = new VideoFileResolver(workRoot),
        };
        ManifestDocument document;
        try
        {
            document = JsonSerializer.Deserialize<ManifestDocument>(File.ReadAllText(VideoFileResolver.ExpandHome(manifestPath)), Json)
                ?? throw new MediaManifestException("manifest가 비어 있다.");
        }
        catch (Exception ex) when (ex is JsonException or IOException or UnauthorizedAccessException)
        {
            throw new MediaManifestException($"수집 manifest를 읽을 수 없다 (scripts/ingest-media.sh 실행 필요): {ex.Message}", ex);
        }

        var problems = new List<string>();
        if (document.Version != SupportedVersion)
        {
            problems.Add($"지원하지 않는 manifest 버전: {document.Version}");
        }

        _entries = new(StringComparer.Ordinal);
        foreach (var item in document.Items)
        {
            if (!VideoResultValidator.IsSafeRelativePath(item.SourceRef) || _roots["source"].Resolve(item.SourceRef) is null)
            {
                problems.Add($"원본 없음 또는 잘못된 경로: {item.SourceRef}");
                continue;
            }

            if (item.Probe.DurationSec <= 0 || item.Playback.Count == 0)
            {
                problems.Add($"길이 또는 재생 후보 없음: {item.SourceRef}");
                continue;
            }

            var variants = new List<PlaybackVariant>();
            foreach (var p in item.Playback)
            {
                var variant = new PlaybackVariant(p.Root, p.Ref, p.MimeType, p.Role);
                if (!Roles.Contains(p.Role) || !p.MimeType.StartsWith("video/", StringComparison.Ordinal) || Resolve(variant) is null)
                {
                    problems.Add($"재생 후보 오류: {item.SourceRef} → {p.Root}/{p.Ref}");
                    continue;
                }

                variants.Add(variant);
            }

            // ADR-011: sentrysearch_service.adapters.library_previews.preview_name과 같은 규약.
            var identity = FormattableString.Invariant($"{item.SourceRef}\n{item.SizeBytes}\n{item.MtimeNs}");
            var hash = Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(identity)));
            _previews[item.SourceRef] = $"preview-v1-{hash}.jpg";
            var title = titles?.GetValueOrDefault(item.SourceRef);
            var entry = new MediaEntry(item.SourceRef, item.Probe.DurationSec, variants)
            {
                Title = string.IsNullOrWhiteSpace(title) ? $"영상 {_entries.Count + 1:D2}" : title,
            };
            if (!_entries.TryAdd(item.SourceRef, entry))
            {
                problems.Add($"중복 sourceRef: {item.SourceRef}");
            }
        }

        if (problems.Count > 0)
        {
            throw new MediaManifestException(
                $"수집 manifest 검증 실패 ({problems.Count}건): {string.Join("; ", problems.Take(10))}");
        }
        Items = _entries.Values.ToArray();
    }

    public IReadOnlyList<MediaEntry> Items { get; }

    public string? PreviewPath(string sourceRef)
    {
        if (!_previews.TryGetValue(sourceRef, out var name) || _roots["work"].Resolve(name) is not { } file)
        {
            return null;
        }

        var info = new FileInfo(file.FullPath);
        return info.LinkTarget is null && info.Length > 0 ? file.FullPath : null;
    }

    public int Count => _entries.Count;

    public MediaEntry? Find(string sourceRef) => _entries.GetValueOrDefault(sourceRef);

    /// <summary>재생 후보를 실제 파일로 해석한다. 루트 밖(링크 포함)·없는 파일은 null.</summary>
    public ResolvedVideo? Resolve(PlaybackVariant variant) =>
        _roots.TryGetValue(variant.Root, out var resolver) ? resolver.Resolve(variant.Ref) : null;

    /// <summary>"video/webm; codecs=..." → "video/webm" (HTTP Content-Type).</summary>
    public static string ContentType(PlaybackVariant variant) => variant.MimeType.Split(';', 2)[0].Trim();

    private sealed record ManifestDocument(int Version, string GeneratedAt, string ConfigSha256, ManifestEngine Engine, IReadOnlyList<ManifestItem> Items);

    private sealed record ManifestEngine(string Probe, string Transcoder);

    private sealed record ManifestItem(
        string SourceRef, long SizeBytes, long MtimeNs, ManifestProbe Probe, ManifestFile Index, IReadOnlyList<ManifestPlayback> Playback);

    private sealed record ManifestProbe(
        string Container, string VideoCodec, string? AudioCodec, int Width, int Height, double DurationSec, double StartOffsetSec);

    private sealed record ManifestFile(string Root, string Ref);

    private sealed record ManifestPlayback(string Root, string Ref, string MimeType, string Role);
}

public sealed class MediaManifestException(string message, Exception? inner = null) : Exception(message, inner);
