using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using Harness.Core.Video;
using Harness.Infrastructure.Video;
using Microsoft.Extensions.Options;

namespace Harness.Api.Endpoints;

/// <summary>검색 구간 미리보기 JPEG. 패키지 ffmpeg(Media:FfmpegPath, 기동 시 검증)로만 추출한다 (ADR-011).</summary>
internal sealed partial class ThumbnailReader(MediaManifestCatalog catalog, IOptions<MediaOptions> options, ILogger<ThumbnailReader> logger) : IDisposable
{
    private readonly SemaphoreSlim _slots = new(2);

    public async Task<IResult> ReadAsync(MediaEntry? entry, double seconds, CancellationToken ct)
    {
        if (entry is null || catalog.Resolve(entry.Playback[0]) is not { } file)
        {
            return ApiProblems.NotFound("영상을 찾을 수 없습니다.");
        }

        await _slots.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
            timeout.CancelAfter(TimeSpan.FromSeconds(10));
            using var process = new Process
            {
                StartInfo = new ProcessStartInfo(options.Value.FfmpegPath!)
                {
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    ArgumentList =
                    {
                        "-nostdin", "-loglevel", "quiet", "-threads", "2", "-ss", seconds.ToString(CultureInfo.InvariantCulture),
                        "-protocol_whitelist", "file", "-i", file.FullPath, "-frames:v", "1", "-vf", "scale=400:224:force_original_aspect_ratio=decrease",
                        "-threads", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
                    },
                },
            };
            process.Start();
            using var buffer = new MemoryStream();
            try
            {
                await process.StandardOutput.BaseStream.CopyToAsync(buffer, timeout.Token).ConfigureAwait(false);
                await process.WaitForExitAsync(timeout.Token).ConfigureAwait(false);
            }
            finally
            {
                if (!process.HasExited)
                {
                    process.Kill();
                }
            }

            if (process.ExitCode == 0 && buffer.Length > 0)
            {
                return Results.File(buffer.ToArray(), "image/jpeg");
            }
        }
        catch (Exception ex) when (ex is Win32Exception or IOException || (ex is OperationCanceledException && !ct.IsCancellationRequested))
        {
            LogFailure(logger, ex);
        }
        finally
        {
            _slots.Release();
        }

        return ApiProblems.NotFound("미리보기를 만들 수 없습니다.");
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "영상 미리보기 생성 실패")]
    private static partial void LogFailure(ILogger logger, Exception error);

    public void Dispose() => _slots.Dispose();
}
