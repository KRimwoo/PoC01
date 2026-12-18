using System.Globalization;
using System.Text.RegularExpressions;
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
    TimeProvider clock,
    FlightIndex? flights = null,
    DetailSearch? detail = null,
    MotionIndex? motion = null, GyroIndex? gyro = null) : IWorkflow
{
    public string Id => VideoTasks.Search;

    public async Task<WorkflowOutcome> RunAsync(WorkflowContext context, CancellationToken ct)
    {
        var sources = context.Generation.Sources;
        var selectedFlights = sources is null ? flights : flights?.Within(sources, media);
        var intent = context.Intent;
        var text = context.Generation.RequestText;
        var previous = await PreviousResults.ResolveAsync(context, matchRefs, media, selectedFlights, clock.GetUtcNow(), ct).ConfigureAwait(false);
        // Highlights ranks the whole collection. Never drop a scene qualifier or a measurement.
        var highlights = previous is null && Regex.IsMatch(text.Trim(),
            @"^(?:전체\s*영상(?:에서|\s*중)?\s*)?(?:평소와\s*다른|다른\s*영상과\s*다른|드문|특이한|이례적인|이상\s*현상|이상한)(?:\s*(?:장면|구간|영상))?(?:을|를)?\s*(?:좀\s*)?(?:찾아|보여|골라)?\s*(?:줘|주세요|줘요)?[.?!]?$");
        var estimateRequested = previous is null && MotionIndex.IsRequested(text);
        var scene = previous is null && !estimateRequested ? FlightIndex.SceneQuery(text, intent.Scene) : null;
        var estimate = estimateRequested || (previous is null && scene is null && selectedFlights?.HasRecords != true &&
            FlightIndex.IsMeasurement(text) && MotionIndex.IsDirectional(text) && motion?.Available == true);
        MotionResult? predicted = estimate
            ? (motion ?? throw new WorkflowFailureException(FailureCodes.SearchFailed, "영상 추정 자료가 없습니다.")).Search(text, intent.TopK, sources)
            : null;
        if (!highlights && !estimate && previous is null && intent.Route == "combined" && scene is null && !FlightIndex.IsMeasurement(text))
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "복합 조건을 확인하지 못했습니다. 장면과 고도 조건을 구체적으로 입력하세요.");
        if (!estimate && FlightIndex.IsMeasurement(text) && selectedFlights?.HasRecords != true)
            throw new WorkflowFailureException(FailureCodes.SearchFailed, "비행 기록이 연결되어 있지 않아 조건을 확인할 수 없습니다.");
        var query = !highlights && !estimate && previous is null && scene is null ? intent.Query : text;
        if (query.Length > 500)
            throw new WorkflowFailureException(FailureCodes.IntentRejected, "복합 질문은 500자 이내로 입력하세요.");
        var measured = !estimate && previous is null && scene is null ? selectedFlights?.Search(text, intent.TopK) : null;
        var source = highlights ? "highlights" : estimate ? "motion" : previous is not null ? "previous" : scene is not null ? "combined" : measured is null ? "visual" : "telemetry";
        CombinedSearch? combined = null;
        await context.SetStateAsync(GenerationState.Searching, "영상 검색", ct, new JsonObject
        {
            ["selectedVideoCount"] = sources?.Count,
            ["source"] = source,
            ["suggestedRoute"] = intent.Route,
            ["previousAction"] = previous?.Action,
            ["scene"] = scene,
            ["workflow"] = intent.Workflow,
            ["query"] = query,
            ["topK"] = intent.TopK,
        }).ConfigureAwait(false);
        await context.Progress.UpdateAsync("searching", $"'{query}' 장면을 검색하고 있습니다.", ct).ConfigureAwait(false);

        VideoSearchResponse response;
        VideoSearchResponse? fine = null;
        try
        {
            response = previous?.Response ?? predicted?.Response ?? measured ?? await search.SearchTextAsync(scene ?? intent.Query, intent.TopK, context.Scenarios.Search, ct, scene is not null, highlights, sources).ConfigureAwait(false);
            if (scene is not null && detail is not null)
            {
                fine = await detail.Client.SearchTextAsync(scene, intent.TopK, context.Scenarios.Search, ct, true, sources: sources).ConfigureAwait(false);
                VideoResultValidator.Validate(fine, 2000);
                if (fine.Results.Any(h => media.Find(h.SourceRef) is not { } entry || h.EndSec > entry.DurationSec + 0.1))
                    throw new WorkflowFailureException(FailureCodes.SearchResponseInvalid, "세부 검색 결과와 영상 목록이 일치하지 않습니다.");
            }
        }
        catch (ServiceCallException ex)
        {
            throw new WorkflowFailureException(FailureCodes.SearchFailed, "영상 검색 서비스 오류로 결과를 가져오지 못했습니다.", ex);
        }

        VideoResultValidator.Validate(response, scene is null ? intent.TopK : 2000);
        if (sources is not null && (response.Results.Any(r => !sources.Contains(r.SourceRef)) ||
            fine?.Results.Any(r => !sources.Contains(r.SourceRef)) == true))
            throw new WorkflowFailureException(FailureCodes.SearchResponseInvalid, "선택 범위 밖의 검색 결과가 있습니다.");
        var unprepared = response.Results.Select(r => r.SourceRef).Where(r => media.Find(r) is null).Distinct().ToList();
        if (unprepared.Count > 0)
        {
            // 다른 영상으로 바꾸거나 빼지 않는다: 인덱스와 수집 결과가 어긋난 설정 오류다 (CLAUDE.md §5).
            throw new WorkflowFailureException(
                VideoFailureCodes.MediaNotPrepared,
                $"검색된 영상 {unprepared.Count}건이 재생 준비(수집)되지 않았습니다. scripts/ingest-media.sh를 실행하세요.");
        }

        if (scene is not null)
        {
            combined = selectedFlights!.Combine(text.Replace(scene, "", StringComparison.Ordinal), intent.TopK, response, fine);
            response = combined.Response;
            VideoResultValidator.Validate(response, intent.TopK);
        }

        if (highlights)
        {
            response = response with
            {
                Evidence = response.Results.Select(hit => string.Create(CultureInfo.InvariantCulture,
                    $"SentrySearch · 드문 장면 후보 · 가까운 구간 최대 10개와의 평균 거리 {hit.Score:0.0000}")).ToArray(),
            };
        }

        var issued = await IssueMatchRefsAsync(context.Generation, response, ct).ConfigureAwait(false);

        var results = ToResultItems(issued);
        if (options.ComposeStrategy == "adaptive" && !estimate && issued.Count > 1)
        {
            for (var i = 0; i < issued.Count; i++)
            {
                var r = issued[i];
                if (flights?.AltitudeRange(new(r.SourceRef, r.StartSec, r.EndSec, r.Score)) is { } alt)
                {
                    results[i]!["peakAltitudeM"] = Math.Round(alt.Peak, 2);
                    results[i]!["deltaAltitudeM"] = Math.Round(alt.Change, 2);
                }
                if (gyro?.Find(r.SourceRef, r.StartSec, r.EndSec) is { } sample)
                {
                    results[i]!["rotationDps"] = Math.Round(sample.Rotation, 2);
                    results[i]!["jitterDps"] = Math.Round(sample.Jitter, 2);
                }
            }
        }
        if (response.Evidence is { } evidence)
        {
            for (var i = 0; i < results.Count; i++)
            {
                results[i]!.AsObject().Remove("score");
                results[i]!["evidence"] = evidence[i];
            }
        }

        await context.SetStateAsync(GenerationState.Composing, "결과 화면 구성", ct, new JsonObject
        {
            ["model"] = response.Index.Model,
            ["backend"] = response.Index.Backend,
            ["previousAction"] = previous?.Action,
            ["previousCount"] = previous?.Count,
            ["highlights"] = highlights,
            ["motion"] = predicted is null ? null : new JsonObject
            {
                ["analyzed"] = predicted.Analyzed,
                ["unknown"] = predicted.Unknown,
                ["videos"] = predicted.Videos,
                ["windowSec"] = 10,
                ["usedTelemetry"] = false,
            },
            ["combined"] = combined is null ? null : new JsonObject
            {
                ["scene"] = scene,
                ["condition"] = combined.Condition,
                ["scanned"] = combined.Scanned,
                ["candidates"] = combined.Candidates,
                ["linked"] = combined.WithFlight,
                ["detail"] = combined.Detail is { } d ? new JsonObject
                {
                    ["scanned"] = d.Scanned,
                    ["cutoff"] = d.Cutoff,
                    ["retained"] = d.Retained,
                } : null,
                ["cutoff"] = combined.Cutoff,
                ["explanation"] = combined.Explanation,
            },
            ["elapsedMs"] = response.ElapsedMs,
            ["resultCount"] = results.Count,
            ["videoCount"] = issued.Select(r => r.SourceRef).Distinct().Count(),
            ["results"] = results.DeepClone(),
        }).ConfigureAwait(false);
        await context.Progress.UpdateAsync("composing", "결과 화면을 구성하고 있습니다.", ct).ConfigureAwait(false);

        var surfaceId = context.SurfaceIdFor("result");
        var compose = await ComposeAsync(context, surfaceId, query, results, options.ComposeStrategy!, ct).ConfigureAwait(false);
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
        var errors = options.EnableTaskContract == true
            ? VideoTaskContract.Check(compose.Messages, surfaceId, results, query).ToList()
            : [];
        if (unknown.Count > 0)
        {
            diagnostics["rejectedReferences"] = new JsonArray([.. unknown.Select(u => JsonValue.Create(u))]);
            errors.Add("references");
        }

        var fallbackUsed = compose.FallbackUsed;
        if (errors.Count > 0)
        {
            if (!fallbackUsed && options.ComposeStrategy != "fallback_only")
            {
                compose = await ComposeAsync(context, surfaceId, query, results, "fallback_only", ct).ConfigureAwait(false);
                diagnostics["fallbackCompose"] = compose.Diagnostics.DeepClone();
                fallbackUsed = true;
            }

            if (MatchRefs.FindReferences(compose.Messages).Any(r => !allowed.Contains(r)))
            {
                throw new WorkflowFailureException(FailureCodes.UiReferenceInvalid, "결과 화면이 발급되지 않은 영상을 참조합니다.");
            }

            if (options.EnableTaskContract == true &&
                VideoTaskContract.Check(compose.Messages, surfaceId, results, query).Length > 0)
            {
                throw new WorkflowFailureException(VideoFailureCodes.UiContractInvalid, "기본 화면이 검색 결과와 맞지 않아 표시를 중단했습니다.");
            }
        }

        JsonObject? report = null;
        if (options.EnableTaskContract == true)
        {
            report = new JsonObject
            {
                ["dynamic"] = (options.ComposeStrategy is "dynamic" or "adaptive") && !fallbackUsed,
                ["strategy"] = options.ComposeStrategy,
                ["view"] = Presentation(compose.Messages, results.Count),
                ["rejected"] = new JsonArray([.. errors.Select(e => JsonValue.Create(e))]),
            };
            diagnostics["taskContract"] = report;
        }

        await context.SendSurfaceAsync(surfaceId, compose.Messages, ct).ConfigureAwait(false);
        var doneMessage = issued.Count > 0
            ? string.Create(CultureInfo.InvariantCulture, $"검색 결과 {issued.Count}건")
            : "검색 결과가 없습니다.";
        await context.Progress.UpdateAsync("done", doneMessage, ct).ConfigureAwait(false);
        return new WorkflowOutcome(issued.Count, fallbackUsed, diagnostics, report);
    }

    private static string Presentation(JsonArray messages, int count)
    {
        if (count == 0)
        {
            return "empty";
        }

        var components = messages[0]!["createSurface"]!["components"]!.AsArray();
        var names = components.Select(n => (string?)n!["component"]).ToHashSet(StringComparer.Ordinal);
        return names.Contains("VideoGrid") ? "grid" : names.Contains("VideoScoreChart") ? "scores" : "detail";
    }

    private async Task<ComposeResult> ComposeAsync(
        WorkflowContext context, string surfaceId, string query, JsonArray results, string strategy, CancellationToken ct)
    {
        var request = new ComposeRequest(
            surfaceId,
            VideoTasks.Search,
            query,
            results.DeepClone().AsArray(),
            [],
            context.Generation.RendererCapabilities,
            new ComposeOptions("express", options.MaxComposeAttempts, strategy,
                strategy is "dynamic" or "adaptive" ? context.Generation.RequestText : null));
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
    private JsonArray ToResultItems(IReadOnlyList<MatchRefRecord> issued)
    {
        return new JsonArray([.. issued.Select((r, i) => (JsonNode)new JsonObject
        {
            ["matchRef"] = r.MatchRef,
            ["title"] = media.Find(r.SourceRef)!.Title,
            ["startSec"] = r.StartSec,
            ["endSec"] = r.EndSec,
            ["score"] = r.Score,
            ["rank"] = i + 1,
        })]);
    }
}
