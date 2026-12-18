using System.Net;
using Harness.Tests.Support;
using Microsoft.Extensions.Options;

namespace Harness.Tests;

public sealed class HealthEndpointTests
{
    [Fact]
    public async Task Live_and_ready_return_ok_after_service_guard_passes()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();

        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync(new Uri("/health/live", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync(new Uri("/health/ready", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task Unknown_path_returns_not_found()
    {
        using var factory = new HarnessFactory();
        using var client = factory.CreateClient();

        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/no-such-endpoint", UriKind.Relative))).StatusCode);
    }

    [Theory]
    [InlineData("{}")]
    [InlineData("not json")]
    [InlineData("""{"version":1,"generatedAt":"x","configSha256":"x","engine":{"probe":"p","transcoder":"t"},"items":[],"extra":1}""")]
    public void Invalid_media_manifest_fails_startup(string manifest)
    {
        using var factory = new HarnessFactory();
        File.WriteAllText(factory.ManifestPath, manifest);

        Assert.ThrowsAny<Exception>(() => factory.CreateClient());
    }

    [Fact]
    public void Manifest_referencing_missing_or_outside_files_fails_startup()
    {
        using var factory = new HarnessFactory();
        File.WriteAllText(factory.ManifestPath, TestManifest.Json(
            TestManifest.Item("public/a.webm", 10, ("work", "../secret.txt", "video/webm", "proxy")),
            TestManifest.Item("public/missing.mp4", 10, ("source", "public/a.webm", "video/webm", "original"))));

        var ex = Assert.ThrowsAny<Exception>(() => factory.CreateClient());
        Assert.Contains("2건", ex.ToString(), StringComparison.Ordinal);
    }

    [Fact]
    public void Missing_required_configuration_fails_startup()
    {
        using var factory = new HarnessFactory(configure: s => s.Remove("Media:ManifestPath"));

        var ex = Assert.Throws<OptionsValidationException>(() => factory.CreateClient());
        Assert.Contains("Media:ManifestPath", ex.Message, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("relative/ffmpeg")]
    [InlineData("/nonexistent/ffmpeg")]
    public void Packaged_ffmpeg_path_is_required_and_never_falls_back_to_system(string? path)
    {
        // ADR-011: 시스템 PATH의 ffmpeg로 대체하지 않는다.
        using var factory = new HarnessFactory(configure: s => s["Media:FfmpegPath"] = path);

        var ex = Assert.Throws<OptionsValidationException>(() => factory.CreateClient());
        Assert.Contains("Media:FfmpegPath", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Task_contract_flag_must_be_explicit()
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:EnableTaskContract"] = null);

        var ex = Assert.Throws<OptionsValidationException>(() => factory.CreateClient());
        Assert.Contains("VideoWorkflow:EnableTaskContract", ex.Message, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("llm_always")]
    public void Compose_strategy_must_be_configured_explicitly(string? strategy)
    {
        using var factory = new HarnessFactory(configure: s => s["VideoWorkflow:ComposeStrategy"] = strategy);

        var ex = Assert.Throws<OptionsValidationException>(() => factory.CreateClient());
        Assert.Contains("VideoWorkflow:ComposeStrategy", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Gpu_profile_refuses_to_start_with_mock_providers()
    {
        // CLAUDE.md §3: 실제 환경에서 Mock으로 묵시적으로 대체하지 않는다.
        using var factory = new HarnessFactory(profile: "gpu");

        var ex = Assert.Throws<InvalidOperationException>(() => factory.CreateClient());
        Assert.Contains("mock", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Egress_policy_mismatch_refuses_to_start()
    {
        using var factory = new HarnessFactory();
        factory.Stubs.EgressPolicy = "public";

        var ex = Assert.Throws<InvalidOperationException>(() => factory.CreateClient());
        Assert.Contains("egress", ex.Message, StringComparison.Ordinal);
    }
}
