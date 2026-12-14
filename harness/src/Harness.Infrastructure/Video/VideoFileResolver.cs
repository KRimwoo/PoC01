using Harness.Core.Video;

namespace Harness.Infrastructure.Video;

/// <summary>sourceRef를 영상 루트 안의 실제 파일로 해석한다. 루트 밖(심볼릭 링크 포함)은 거부한다 (ARCHITECTURE §9).</summary>
public sealed class VideoFileResolver
{
    private static readonly Dictionary<string, string> ContentTypes = new(StringComparer.OrdinalIgnoreCase)
    {
        [".webm"] = "video/webm",
        [".mp4"] = "video/mp4",
        [".m4v"] = "video/mp4",
        [".mov"] = "video/quicktime",
        [".mkv"] = "video/x-matroska",
        [".ogv"] = "video/ogg",
    };

    private readonly string _root;

    public VideoFileResolver(string videoRoot)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(videoRoot);
        _root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(ExpandHome(videoRoot)));
    }

    public string Root => _root;

    public ResolvedVideo? Resolve(string sourceRef)
    {
        if (!VideoResultValidator.IsSafeRelativePath(sourceRef))
        {
            return null;
        }

        var full = Path.GetFullPath(Path.Combine(_root, sourceRef));
        if (!IsUnderRoot(full))
        {
            return null;
        }

        var file = new FileInfo(full);
        if (!file.Exists)
        {
            return null;
        }

        if (file.LinkTarget is not null)
        {
            var target = file.ResolveLinkTarget(returnFinalTarget: true);
            if (target is null || !IsUnderRoot(Path.GetFullPath(target.FullName)))
            {
                return null;
            }
        }

        var contentType = ContentTypes.GetValueOrDefault(file.Extension, "application/octet-stream");
        return new ResolvedVideo(file.FullName, contentType);
    }

    private bool IsUnderRoot(string fullPath) =>
        fullPath.StartsWith(_root + Path.DirectorySeparatorChar, StringComparison.Ordinal);

    private static string ExpandHome(string path) =>
        path.StartsWith("~/", StringComparison.Ordinal)
            ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), path[2..])
            : path;
}

public sealed record ResolvedVideo(string FullPath, string ContentType);
