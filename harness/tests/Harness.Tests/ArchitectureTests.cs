using System.Reflection;
using NetArchTest.Rules;

namespace Harness.Tests;

/// <summary>
/// docs/ARCHITECTURE.md §7 의존성 규칙을 코드로 강제한다.
/// </summary>
public sealed class ArchitectureTests
{
    private static readonly Assembly CoreAssembly = typeof(Harness.Core.Generations.GenerationState).Assembly;
    private static readonly Assembly InfrastructureAssembly = typeof(Harness.Infrastructure.Services.ServiceEndpoints).Assembly;
    private static readonly Assembly ApiAssembly = typeof(Program).Assembly;

    [Fact]
    public void Core_does_not_depend_on_web_http_storage_or_outer_layers()
    {
        var result = Types.InAssembly(CoreAssembly)
            .ShouldNot()
            .HaveDependencyOnAny(
                "Microsoft.AspNetCore",
                "System.Net.Http",
                "Microsoft.Data.Sqlite",
                "Harness.Infrastructure",
                "Harness.Api")
            .GetResult();

        AssertSuccessful(result);
    }

    [Fact]
    public void Infrastructure_does_not_depend_on_api()
    {
        var result = Types.InAssembly(InfrastructureAssembly)
            .ShouldNot()
            .HaveDependencyOn("Harness.Api")
            .GetResult();

        AssertSuccessful(result);
    }

    [Fact]
    public void Common_platform_code_does_not_depend_on_video_specific_code()
    {
        foreach (var assembly in new[] { CoreAssembly, InfrastructureAssembly })
        {
            var result = Types.InAssembly(assembly)
                .That()
                .DoNotResideInNamespaceContaining(".Video")
                .ShouldNot()
                .HaveDependencyOnAny("Harness.Core.Video", "Harness.Infrastructure.Video")
                .GetResult();

            AssertSuccessful(result);
        }
    }

    [Fact]
    public void Production_assemblies_contain_no_mock_or_fake_types()
    {
        // ADR-005: Mock은 서비스의 provider 모드로만 존재한다. Harness 본 코드에는 Mock/Fake 구현이 없어야 한다.
        foreach (var assembly in new[] { CoreAssembly, InfrastructureAssembly, ApiAssembly })
        {
            var offenders = assembly.GetTypes()
                .Where(t => t.Namespace?.StartsWith("Harness", StringComparison.Ordinal) == true)
                .Where(t => t.Name.Contains("Mock", StringComparison.OrdinalIgnoreCase)
                         || t.Name.Contains("Fake", StringComparison.OrdinalIgnoreCase))
                .Select(t => t.FullName)
                .ToList();

            Assert.Empty(offenders);
        }
    }

    private static void AssertSuccessful(TestResult result)
    {
        var failing = result.FailingTypeNames ?? [];
        Assert.True(result.IsSuccessful, "의존성 규칙 위반: " + string.Join(", ", failing));
    }
}
