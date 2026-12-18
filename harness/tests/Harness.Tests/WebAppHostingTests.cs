using System.Net;
using Harness.Tests.Support;

namespace Harness.Tests;

/// <summary>배포 묶음의 Renderer 정적 파일 제공 (ADR-021).</summary>
public sealed class WebAppHostingTests
{
    private static HarnessFactory WithWebRoot(out string webRoot)
    {
        var root = Directory.CreateTempSubdirectory("harness-web-").FullName;
        File.WriteAllText(Path.Combine(root, "index.html"), "<html>app</html>");
        Directory.CreateDirectory(Path.Combine(root, "assets"));
        File.WriteAllText(Path.Combine(root, "assets", "app.js"), "console.log(1)");
        webRoot = root;
        return new HarnessFactory(configure: s => s["Frontend:StaticRoot"] = root);
    }

    [Fact]
    public async Task Serves_index_assets_and_spa_fallback_but_keeps_api_not_found()
    {
        using var factory = WithWebRoot(out _);
        using var client = factory.CreateClient();

        Assert.Equal("<html>app</html>", await client.GetStringAsync(new Uri("/", UriKind.Relative)));
        Assert.Equal("console.log(1)", await client.GetStringAsync(new Uri("/assets/app.js", UriKind.Relative)));
        Assert.Equal("<html>app</html>", await client.GetStringAsync(new Uri("/some/client/route", UriKind.Relative)));
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/api/no-such", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync(new Uri("/health/ready", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public void Static_root_without_index_fails_startup()
    {
        var empty = Directory.CreateTempSubdirectory("harness-web-empty-").FullName;
        using var factory = new HarnessFactory(configure: s => s["Frontend:StaticRoot"] = empty);

        Assert.ThrowsAny<Exception>(() => factory.CreateClient());
    }

    [Fact]
    public async Task Without_static_root_unknown_path_is_not_found()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();

        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/", UriKind.Relative))).StatusCode);
    }
}
