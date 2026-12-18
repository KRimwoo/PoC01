using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;

namespace Harness.Tests.Support;

/// <summary>임시 DB·영상 루트와 stub 서비스로 Harness를 띄운다. 테스트마다 새로 만든다.</summary>
public sealed class HarnessFactory : WebApplicationFactory<Program>
{
    private readonly Dictionary<string, string?> _settings;

    public HarnessFactory(string profile = "mock", Action<Dictionary<string, string?>>? configure = null)
    {
        Root = Directory.CreateTempSubdirectory("harness-test-").FullName;
        VideoRoot = Path.Combine(Root, "videos");
        Directory.CreateDirectory(Path.Combine(VideoRoot, "public"));
        VideoBytes = [.. Enumerable.Range(0, 1000).Select(i => (byte)(i % 256))];
        File.WriteAllBytes(Path.Combine(VideoRoot, "public", "a.webm"), VideoBytes);
        File.WriteAllBytes(Path.Combine(VideoRoot, "public", "b.webm"), VideoBytes);
        File.WriteAllText(Path.Combine(Root, "secret.txt"), "outside root");
        WorkRoot = Path.Combine(Root, "work");
        Directory.CreateDirectory(Path.Combine(WorkRoot, "proxy", "public"));
        ProxyBytes = [.. Enumerable.Range(0, 500).Select(i => (byte)(255 - (i % 256)))];
        File.WriteAllBytes(Path.Combine(WorkRoot, "proxy", "public", "b.webm.webm"), ProxyBytes);
        ManifestPath = Path.Combine(WorkRoot, "media-manifest.json");
        // 썸네일 경로는 존재만 검사한다. 테스트는 추출 성공 경로를 실행하지 않는다.
        FfmpegPath = Path.Combine(Root, "ffmpeg");
        File.WriteAllText(FfmpegPath, "");
        File.WriteAllText(ManifestPath, TestManifest.Json(
            TestManifest.Item("public/a.webm", 60, ("source", "public/a.webm", "video/webm; codecs=\"vp9\"", "original")),
            TestManifest.Item("public/b.webm", 45.5, ("work", "proxy/public/b.webm.webm", "video/webm; codecs=\"vp9, opus\"", "proxy"))));
        _settings = new()
        {
            ["Harness:Profile"] = profile,
            ["Harness:EgressPolicy"] = "local-only",
            ["Harness:ServiceReadyTimeout"] = "00:00:05",
            ["Harness:EnableDebugEndpoints"] = "true",
            ["Services:A2uiService"] = $"http://{StubServices.A2uiHost}",
            ["Services:SentrySearchService"] = $"http://{StubServices.SearchHost}",
            ["Storage:DatabasePath"] = Path.Combine(Root, "harness.db"),
            ["Media:VideoRoot"] = VideoRoot,
            ["Media:WorkRoot"] = WorkRoot,
            ["Media:ManifestPath"] = ManifestPath,
            ["Media:FfmpegPath"] = FfmpegPath,
            ["VideoWorkflow:ComposeStrategy"] = "baseline",
        };
        configure?.Invoke(_settings);
    }

    public StubServices Stubs { get; } = new();

    public string Root { get; }

    public string VideoRoot { get; }

    public byte[] VideoBytes { get; }

    public string WorkRoot { get; }

    public string ManifestPath { get; }

    public string FfmpegPath { get; }

    public byte[] ProxyBytes { get; }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        foreach (var (key, value) in _settings)
        {
            builder.UseSetting(key, value);
        }

        builder.ConfigureServices(services =>
            services.ConfigureHttpClientDefaults(b => b.ConfigurePrimaryHttpMessageHandler(Stubs.CreateHandler)));
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        try
        {
            Directory.Delete(Root, recursive: true);
        }
        catch (IOException)
        {
            // SQLite 연결 풀이 파일을 잠깐 잡고 있을 수 있다. 임시 디렉터리이므로 무시한다.
        }
    }
}
