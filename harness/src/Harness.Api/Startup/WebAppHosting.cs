using Microsoft.Extensions.FileProviders;

namespace Harness.Api.Startup;

/// <summary>
/// 배포 묶음에서 빌드된 Renderer(frontend/dist)를 Harness가 같은 origin으로 제공한다 (ADR-021).
/// 설정 <c>Frontend:StaticRoot</c>가 없으면 아무것도 하지 않는다(개발: Vite dev server가 /api를 프록시).
/// 설정되어 있으면 절대 경로이고 index.html이 있어야 한다. 아니면 기동 실패.
/// 확장자가 있는 경로(정적 파일)와 /api, /health, /openapi 경로는 SPA 대체 응답(index.html)에서 제외한다: API 404를 HTML로 가리지 않는다.
/// </summary>
internal static class WebAppHosting
{
    public const string ConfigKey = "Frontend:StaticRoot";

    public static void Map(WebApplication app, IConfiguration configuration)
    {
        var root = configuration[ConfigKey];
        if (root is null)
        {
            return;
        }

        if (!Path.IsPathFullyQualified(root) || !File.Exists(Path.Combine(root, "index.html")))
        {
            throw new InvalidOperationException($"{ConfigKey}는 index.html이 있는 절대 경로여야 한다: {root}");
        }

        var files = new PhysicalFileProvider(root);
        app.UseDefaultFiles(new DefaultFilesOptions { FileProvider = files });
        app.UseStaticFiles(new StaticFileOptions { FileProvider = files });
        app.MapFallbackToFile(
            "{*path:nonfile:regex(^(?!api/|api$|health/|health$|openapi/).*$)}",
            "index.html",
            new StaticFileOptions { FileProvider = files });
    }
}
