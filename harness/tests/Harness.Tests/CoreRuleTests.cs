using System.Text.Json.Nodes;
using Harness.Core.Profiles;
using Harness.Core.Video;
using Harness.Infrastructure.Video;

namespace Harness.Tests;

public sealed class CoreRuleTests
{
    private static JsonObject A2ui(string provider, string egress = "local-only") =>
        new() { ["llm"] = new JsonObject { ["provider"] = provider }, ["egressPolicy"] = egress };

    private static JsonObject Search(string provider, string egress = "local-only") =>
        new() { ["provider"] = provider, ["egressPolicy"] = egress };

    [Theory]
    [InlineData("mock", "mock", "mock", 0)]
    [InlineData("local-ai", "mock", "sentrysearch", 0)]
    [InlineData("local-ai", "ollama", "mock", 1)]
    [InlineData("gpu", "mock", "sentrysearch", 1)]
    [InlineData("gpu", "mock", "mock", 2)]
    [InlineData("gpu", "openai_compatible", "sentrysearch", 0)]
    public void Profile_policy_forbids_mock_providers_in_real_profiles(string profile, string llm, string search, int violations)
    {
        Assert.Equal(violations, ProfilePolicy.Check(profile, "local-only", A2ui(llm), Search(search)).Count);
    }

    [Fact]
    public void Profile_policy_requires_matching_egress_policy()
    {
        var result = ProfilePolicy.Check("mock", "local-only", A2ui("mock", "public"), Search("mock"));
        Assert.Single(result);
    }

    [Theory]
    [InlineData("public/a.webm", true)]
    [InlineData("a/b/c.mp4", true)]
    [InlineData("../a.webm", false)]
    [InlineData("a/../../b", false)]
    [InlineData("/etc/passwd", false)]
    [InlineData("C:/x.mp4", false)]
    [InlineData("a\\b.mp4", false)]
    [InlineData("a//b.mp4", false)]
    [InlineData("", false)]
    public void Source_refs_must_be_safe_relative_paths(string sourceRef, bool expected)
    {
        Assert.Equal(expected, VideoResultValidator.IsSafeRelativePath(sourceRef));
    }

    [Fact]
    public void Match_ref_scan_finds_keyed_values_and_well_formed_tokens()
    {
        var issued = MatchRefs.New();
        var node = JsonNode.Parse($$"""
            [{"dataModel": {"results": [{"matchRef": "{{issued}}"}, {"matchRef": "invented"}]},
              "text": "mr_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}]
            """);

        var found = MatchRefs.FindReferences(node);

        Assert.Equal(new HashSet<string> { issued, "invented", "mr_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" }, found);
    }

    [Fact]
    public void Video_resolver_rejects_symlink_escaping_root()
    {
        var root = Directory.CreateTempSubdirectory("resolver-").FullName;
        try
        {
            var outside = Path.Combine(root, "outside.webm");
            File.WriteAllText(outside, "x");
            var videos = Directory.CreateDirectory(Path.Combine(root, "videos")).FullName;
            File.WriteAllText(Path.Combine(videos, "in.webm"), "x");
            File.CreateSymbolicLink(Path.Combine(videos, "link.webm"), outside);
            var resolver = new VideoFileResolver(videos);

            Assert.NotNull(resolver.Resolve("in.webm"));
            Assert.Null(resolver.Resolve("link.webm"));
            Assert.Null(resolver.Resolve("missing.webm"));
        }
        finally
        {
            Directory.Delete(root, recursive: true);
        }
    }
}
