using System.Globalization;
using System.Text.Json.Nodes;
using Harness.Core.Generations;
using Harness.Core.Services;
using Harness.Core.Workflows;

namespace Harness.Core.Video;

/// <summary>UC01 과거 비행영상 검색 (ARCHITECTURE §4 단계 9-15).</summary>
public sealed class VideoSearchWorkflow(
    IVideoSearchService search,
    IMatchRefStore matchRefs,
    IMediaCatalog media,
    VideoWorkflowOptions options,
    TimeProvider clock) : IWorkflow
{
    public string Id => VideoTasks.Search;

    public async Task<WorkflowOutcome> RunAsync(WorkflowContext context, CancellationToken ct)
    {
        var intent = context.Intent;
        await context.SetStateAsync(GenerationState.Searching, "영상 검색", ct).ConfigureAwait(false);
        await context.Progress.UpdateAsync("searching", $"'{intent.Query}' 장면을 검색하고 있습니다.", ct).ConfigureAwait(false);

        VideoSearchResponse response;
        try
        {
            response = await search.SearchTextAsync(intent.Query, intent.TopK, context.Scenarios.Search, ct).ConfigureAwait(false);
        }
        catch (ServiceCallException ex)
        {
            throw new WorkflowFailureException(FailureCodes.SearchFailed, "영상 검색 서비스 오류로 결과를 가져오지 못했습니다.", ex);
        }

        VideoResultValidator.Validate(response, intent.TopK);
        var unprepared = response.Results.Select(r => r.SourceRef).Where(r => media.Find(r) is null).Distinct().ToList();
        if (unprepared.Count > 0)
        {
            // 다른 영상으로 바꾸거나 빼지 않는다: 인덱스와 수집 결과가 어긋난 설정 오류다 (CLAUDE.md §5).
            throw new WorkflowFailureException(
                VideoFailureCodes.MediaNotPrepared,
                $"검색된 영상 {unprepared.Count}건이 재생 준비(수집)되지 않았습니다. scripts/ingest-media.sh를 실행하세요.");
        }

        var issued = await IssueMatchRefsAsync(context.Generation, response, ct).ConfigureAwait(false);

        await context.SetStateAsync(GenerationState.Composing, "결과 화면 구성", ct).ConfigureAwait(false);
        await context.Progress.UpdateAsync("composing", "결과 화면을 구성하고 있습니다.", ct).ConfigureAwait(false);

        var surfaceId = context.SurfaceIdFor("result");
        var results = ToResultItems(issued);
        var compose = await ComposeAsync(context, surfaceId, results, options.ComposeStrategy!, ct).ConfigureAwait(false);
        var diagnostics = new JsonObject
        {
            ["search"] = new JsonObject
            {
                ["index"] = new JsonObject { ["backend"] = response.Index.Backend, ["model"] = response.Index.Model, ["collection"] = response.Index.Collection },
                ["elapsedMs"] = response.ElapsedMs,
                ["resultCount"] = response.Results.Count,
            },
            ["compose"] = compose.Diagnostics.DeepClone(),
        };

        // UC01-R4: 이 Generation에서 발급된 matchRef만 참조해야 한다. 위반하면 고정 템플릿으로 대체한다.
        var allowed = issued.Select(r => r.MatchRef).ToHashSet(StringComparer.Ordinal);
        var unknown = MatchRefs.FindReferences(compose.Messages).Where(r => !allowed.Contains(r)).ToList();
        var fallbackUsed = compose.FallbackUsed;
        if (unknown.Count > 0)
        {
            diagnostics["rejectedReferences"] = new JsonArray([.. unknown.Select(u => JsonValue.Create(u))]);
            compose = await ComposeAsync(context, surfaceId, results, "fallback_only", ct).ConfigureAwait(false);
            diagnostics["fallbackCompose"] = compose.Diagnostics.DeepClone();
            if (MatchRefs.FindReferences(compose.Messages).Any(r => !allowed.Contains(r)))
            {
                throw new WorkflowFailureException(FailureCodes.UiReferenceInvalid, "결과 화면이 발급되지 않은 영상을 참조합니다.");
            }

            fallbackUsed = true;
        }

        await context.SendSurfaceAsync(surfaceId, compose.Messages, ct).ConfigureAwait(false);
        var doneMessage = issued.Count > 0
            ? string.Create(CultureInfo.InvariantCulture, $"검색 결과 {issued.Count}건")
            : "검색 결과가 없습니다.";
        await context.Progress.UpdateAsync("done", doneMessage, ct).ConfigureAwait(false);
        return new WorkflowOutcome(issued.Count, fallbackUsed, diagnostics);
    }

    private async Task<ComposeResult> ComposeAsync(
        WorkflowContext context, string surfaceId, JsonArray results, string strategy, CancellationToken ct)
    {
        var request = new ComposeRequest(
            surfaceId,
            VideoTasks.Search,
            context.Intent.Query,
            results.DeepClone().AsArray(),
            [],
            context.Generation.RendererCapabilities,
            new ComposeOptions("express", options.MaxComposeAttempts, strategy));
        try
        {
            return await context.Ui.ComposeAsync(request, context.Scenarios.Llm, ct).ConfigureAwait(false);
        }
        catch (ServiceCallException ex)
        {
            throw new WorkflowFailureException(FailureCodes.ComposeFailed, "결과 화면을 만들지 못했습니다.", ex);
        }
    }

    private async Task<IReadOnlyList<MatchRefRecord>> IssueMatchRefsAsync(
        GenerationRecord generation, VideoSearchResponse response, CancellationToken ct)
    {
        var expiresAt = clock.GetUtcNow() + options.MatchRefTtl;
        var records = response.Results
            .Select(hit => new MatchRefRecord(
                MatchRefs.New(), generation.GenerationId, generation.SessionId, hit.SourceRef,
                hit.StartSec, hit.EndSec, hit.Score, response.Index, expiresAt))
            .ToList();
        await matchRefs.SaveAsync(records, ct).ConfigureAwait(false);
        return records;
    }

    /// <summary>브라우저로 가는 결과 항목. 파일 경로·파일명은 넣지 않는다 (CLAUDE.md §2.3).</summary>
    private static JsonArray ToResultItems(IReadOnlyList<MatchRefRecord> issued)
    {
        return new JsonArray([.. issued.Select((r, i) => (JsonNode)new JsonObject
        {
            ["matchRef"] = r.MatchRef,
            ["title"] = string.Create(CultureInfo.InvariantCulture, $"결과 {i + 1}"),
            ["startSec"] = r.StartSec,
            ["endSec"] = r.EndSec,
            ["score"] = r.Score,
            ["rank"] = i + 1,
        })]);
    }
}
