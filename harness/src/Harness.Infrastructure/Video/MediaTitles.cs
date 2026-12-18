using System.Text.Json;

namespace Harness.Infrastructure.Video;

/// <summary>Media:TitlesFile 로더. 형식이 틀리면 기동 실패다.</summary>
public static class MediaTitles
{
    public static IReadOnlyDictionary<string, string>? Load(string? path)
    {
        if (path is null)
        {
            return null;
        }

        try
        {
            return JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(path))
                ?? throw new MediaManifestException($"제목 파일이 비어 있다: {path}");
        }
        catch (JsonException ex)
        {
            throw new MediaManifestException($"제목 파일 형식 오류(JSON 객체 {{sourceRef: 제목}}): {path}", ex);
        }
    }
}
