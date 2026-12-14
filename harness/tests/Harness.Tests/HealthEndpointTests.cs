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

    [Fact]
    public void Missing_required_configuration_fails_startup()
    {
        using var factory = new HarnessFactory(configure: s => s.Remove("Media:VideoRoot"));

        var ex = Assert.Throws<OptionsValidationException>(() => factory.CreateClient());
        Assert.Contains("Media:VideoRoot", ex.Message, StringComparison.Ordinal);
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
