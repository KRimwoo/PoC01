namespace Harness.Infrastructure.Storage;

public sealed class StorageOptions
{
    public const string SectionName = "Storage";

    /// <summary>SQLite 파일 경로. 설정으로만 받는다 (실행 산출물이므로 Git 밖).</summary>
    public string? DatabasePath { get; set; }
}
