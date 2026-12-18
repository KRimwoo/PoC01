using Harness.Core.Video;

namespace Harness.Tests;

public sealed class FlightIndexTests
{
    private sealed class Catalog : IMediaCatalog
    {
        public MediaEntry Find(string sourceRef) => new(sourceRef, 20, []);
    }

    private static FlightSeries Series() => new("demo.mp4",
        [.. Enumerable.Range(0, 401).Select(i => i / 20.0)],
        [.. Enumerable.Range(0, 401).Select(i => i < 200 ? 350.0 : 410.0)],
        [.. Enumerable.Range(0, 401).Select(i => i < 300)]);

    [Fact]
    public void Scene_search_is_independent_of_flight_data()
    {
        var index = new FlightIndex([Series()], new Catalog());
        Assert.Null(index.Search("주차장이 보이는 장면", 5));
        Assert.Null(index.Points("other.mp4", 0, 10));
        Assert.Empty(index.Search("고도 500m 이상", 5)!.Results);
    }

    [Theory]
    [InlineData("고도 400미터 이상", 10, 20)]
    [InlineData("고도가 370m 미만인 구간", 0, 10)]
    [InlineData("차량 기록이 끊긴 구간", 15, 20)]
    [InlineData("고도가 가장 빠르게 오른 구간", 0, 10)]
    public void Measured_ranges_follow_recorded_time(string request, double start, double end)
    {
        var index = new FlightIndex([Series()], new Catalog());
        var response = index.Search(request, 5)!;
        var hit = Assert.Single(response.Results);
        Assert.Equal(start, hit.StartSec);
        Assert.Equal(end, hit.EndSec);
        Assert.Single(response.Evidence!);
        var points = index.Points(hit.SourceRef, start, end)!;
        Assert.All(points, p => Assert.InRange(p.Second, start, end));
    }

    [Fact]
    public void Rejects_gaps_in_drone_samples()
    {
        var series = Series();
        series.Times[3] = 1;
        Assert.Throws<InvalidDataException>(() => new FlightIndex([series], new Catalog()));
    }

    [Fact]
    public void Combined_search_recalculates_inside_the_selected_visual_chunk()
    {
        var index = new FlightIndex([Series()], new Catalog());
        var visual = new VideoSearchResponse(
            [new("demo.mp4", 5, 20, 0.9), new("demo.mp4", 0, 10, 0.2), new("other.mp4", 1, 12, 0.1)],
            new("mlx", "vector", "demo"), 5);
        var match = index.Combine("고도가 가장 빠르게 오른 구간", 1, visual);
        var hit = Assert.Single(match.Response.Results);
        Assert.Equal(5, hit.StartSec);
        Assert.Equal(15, hit.EndSec);
        Assert.Contains("0.9000", Assert.Single(match.Response.Evidence!)!, StringComparison.Ordinal);
        Assert.Empty(index.Combine("고도 500m 이상", 5, visual).Response.Results);
        Assert.Equal(10, Assert.Single(index.Combine("고도 400m 이상", 5, visual).Response.Results).StartSec);
    }

    [Fact]
    public void Missing_telemetry_and_partial_windows_cannot_borrow_other_data()
    {
        var index = new FlightIndex([Series()], new Catalog());
        foreach (var source in new[] { "other.mp4", "demo.mp4" })
        {
            var visual = new VideoSearchResponse(
                [new(source, 7, 12, 0.9), new("demo.mp4", 0, 20, 0.2), new("demo.mp4", 1, 18, 0.1)],
                new("mlx", "vector", "demo"), 5);
            var result = index.Combine("고도가 가장 빠르게 오른 구간", 5, visual);
            Assert.Empty(result.Response.Results);
            Assert.Equal(source == "demo.mp4" ? 1 : 0, result.WithFlight);
        }
    }

    [Fact]
    public void Explicit_scene_survives_model_omission()
    {
        Assert.Equal("주차장이 보이는 장면", FlightIndex.SceneQuery("주차장이 보이는 장면 중 고도가 가장 빠르게 오른 구간", null));
        Assert.Null(FlightIndex.SceneQuery("고도 400m 이상인 장면을 모두 찾아줘", null));
        Assert.Null(FlightIndex.SceneQuery("고도가 가장 빠르게 오른 구간", "주차장이 보이는 장면"));
        Assert.Null(FlightIndex.SceneQuery("고도 400m 이상인 장면을 모두 찾아줘", "고도 400m 이상인 장면"));
        Assert.Equal("공원", FlightIndex.SceneQuery("고도 400m 이상에서 공원 찾아줘", "공원"));
    }

    [Fact]
    public void Variants_preserve_threshold_and_climb_and_peak_is_limited_to_candidate()
    {
        var index = new FlightIndex([Series()], new Catalog());
        Assert.Equal("주차장을 지나는", FlightIndex.SceneQuery("주차장을 지나는 동안 제일 급하게 상승한 부분 찾아줘", null));
        Assert.Equal(10, Assert.Single(index.Search("고도가 400미터를 넘는 구간", 5)!.Results).StartSec);
        Assert.Equal(350, index.Peak(new("demo.mp4", 0, 9, 0.8))!.Hit.Score);
        Assert.Null(index.Peak(new("missing.mp4", 0, 20, 0.9)));
    }

    private static VideoSearchResponse Scenes(params VideoSearchHit[] high) =>
        new([.. high, .. Enumerable.Range(0, 6).Select(i => new VideoSearchHit("other.mp4", i, i + 1, 0.1))],
            new("mlx", "vector", "demo"), 5);

    [Fact]
    public void Detail_filter_rejects_false_positives_and_never_borrows_a_different_video()
    {
        var index = new FlightIndex([Series()], new Catalog());
        var primary = Scenes(new VideoSearchHit("demo.mp4", 0, 20, 0.9));
        var fine = Scenes(new VideoSearchHit("other.mp4", 0, 12, 0.95));
        Assert.Single(index.Combine("고도 상승", 5, primary).Response.Results);
        var answer = index.Combine("고도 상승", 5, primary, fine);
        Assert.Equal(0, answer.Detail!.Retained);
        Assert.Empty(answer.Response.Results);
        Assert.Contains("세부 장면", answer.Explanation, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData(8, 1)]
    [InlineData(9, 0)]
    public void Only_continuous_short_windows_can_support_a_ten_second_change(double start, int expected)
    {
        var index = new FlightIndex([Series()], new Catalog());
        var primary = Scenes(new VideoSearchHit("demo.mp4", 2, 19, 0.9));
        var fine = Scenes(new("demo.mp4", start, 18, 0.93), new("demo.mp4", 0, 8, 0.93));
        var result = index.Combine("고도 상승", 1, primary, fine);
        Assert.Equal(1, result.Detail!.Retained);
        Assert.Equal(expected, result.Response.Results.Count);
        if (expected == 0) return;
        var hit = Assert.Single(result.Response.Results);
        Assert.Equal(2, hit.StartSec);
        Assert.Equal(12, hit.EndSec);
        Assert.Contains("0.9300", Assert.Single(result.Response.Evidence!), StringComparison.Ordinal);
    }

    [Fact]
    public void Detail_rejects_wrong_model_and_coarse_windows()
    {
        var index = new FlightIndex([Series()], new Catalog());
        var primary = Scenes(new VideoSearchHit("demo.mp4", 0, 20, 0.9));
        var fine = Scenes(new VideoSearchHit("demo.mp4", 0, 12, 0.9));
        Assert.Throws<Harness.Core.Generations.WorkflowFailureException>(() => index.Combine("최고 고도", 1, primary, primary));
        Assert.Throws<Harness.Core.Generations.WorkflowFailureException>(() => index.Combine("최고 고도", 1, primary,
            fine with { Index = fine.Index with { Model = "another" } }));
    }
}
