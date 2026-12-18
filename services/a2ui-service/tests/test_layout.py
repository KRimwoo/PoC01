import pytest

from a2ui_service.domain.compose import UiCompileError
from a2ui_service.domain.tasks.layout import to_express
from a2ui_service.domain.tasks.video_search import ResultItem


@pytest.mark.parametrize(
    "text",
    [
        '{"rows":[["player"]]}',
        '{"rows":[["list","player"],["player"]]}',
        '{"rows":[["list","player","chart"]]}',
        '{"rows":[["player","list"]],"results":[]}',
        '{"rows":[["script"],["player","list"]]}',
    ],
)
def test_reject_invalid_plans(text: str) -> None:
    with pytest.raises(UiCompileError):
        to_express(text, "s", "해안선", [])


def test_same_results_can_be_reordered_without_changing_values() -> None:
    results = [ResultItem("mr_1", "해안선", 10, 20, 0.75, 1)]
    vertical = to_express('{"rows":[["player"],["list"]]}', "s", "해안선", results)
    horizontal = to_express('{"rows":[["list","player"]]}', "s", "해안선", results)
    assert "Column([title, player, result_list, refine_row])" in vertical
    assert "Row([result_list, player])" in horizontal
    assert vertical.splitlines()[:4] == horizontal.splitlines()[:4]


def test_adaptive_prompt_uses_data_without_media_identifiers() -> None:
    from a2ui_service.domain.tasks import adaptive

    items = [
        ResultItem("mr_secret", "해안선", 0, 20, 0.75, 1),
        ResultItem("mr_other", "습지", 20, 45, 0.44, 2),
    ]
    prompt = adaptive.prompt("모두 찾아줘", "해안선", items)
    assert "mr_secret" not in prompt
    assert '"distinctTitles": 2' in prompt
    assert '"scoreRange": [0.44, 0.75]' in prompt
    for purpose, block in [
        ("inspect", "VideoPlayer"),
        ("review", "VideoGrid"),
        ("compare_scores", "VideoScoreChart"),
    ]:
        assert block in adaptive.to_express('{"purpose":"' + purpose + '"}', "s", "해안선", items)
    with pytest.raises(UiCompileError):
        adaptive.to_express('{"purpose":"unknown"}', "s", "해안선", items)


def test_best_match_does_not_become_a_grid_due_to_candidate_count() -> None:
    from a2ui_service.domain.tasks import adaptive

    items = [ResultItem("mr_1", "A", 0, 5, 0.7, 1), ResultItem("mr_2", "B", 1, 5, 0.6, 2)]
    for request, purpose, expected in [
        ("가장 선명한 구간을 찾아줘", "review", "VideoPlayer"),
        ("건물 등장 장면을 전부 찾아줘", "inspect", "VideoGrid"),
        ("유사도 차이를 알려줘", "inspect", "VideoScoreChart"),
    ]:
        assert expected in adaptive.to_express('{"purpose":"' + purpose + '"}', "s", "장면", items, request)


def test_measurements_carry_evidence_without_similarity_scores() -> None:
    from a2ui_service.domain.tasks import adaptive

    items = [ResultItem(f"mr_{i}", "공원", 0, 20, None, i, "고도 350 m") for i in (1, 2)]
    output = adaptive.to_express('{"purpose":"compare_scores"}', "s", "고도 비교", items)
    assert "VideoScoreChart" not in output
    assert "score:" not in output
    assert "고도 350 m" in output


@pytest.mark.parametrize(
    ("scores", "request_text", "grid", "chart"),
    [
        ([0.7, 0.0], "모두 보고 점수 비교", True, True),
        ([0.7, None], "모두 보고 점수 비교", True, False),
        ([None, None], "모든 구간을 한눈에", True, False),
        ([0.7], "모두 보고 점수 비교", False, False),
        ([0.7, 0.6], "점수 없이 모두 보여줘", True, False),
    ],
)
def test_independent_composition_constraints(
    scores: list[float | None], request_text: str, grid: bool, chart: bool
) -> None:
    from a2ui_service.domain.tasks import adaptive

    items = [
        ResultItem(f"mr_{i}", "공원", 0, 20, score, i, "고도 350 m" if score is None else None)
        for i, score in enumerate(scores, 1)
    ]
    output = adaptive.to_express('{"purpose":"compare_scores"}', "s", "공원", items, request_text)
    assert ("VideoGrid" in output) == grid
    assert ("VideoScoreChart" in output) == chart
    assert ("VideoPlayer" in output) != grid


def test_dynamic_chart_requires_scores() -> None:
    items = [ResultItem("mr_1", "공원", 0, 20, None, 1, "고도 350 m")]
    with pytest.raises(UiCompileError, match="scored"):
        to_express('{"rows":[["chart"],["list","player"]]}', "s", "고도", items)
