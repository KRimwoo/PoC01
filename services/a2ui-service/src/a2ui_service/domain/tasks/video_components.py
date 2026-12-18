"""Video component semantics and shared A2UI data bindings."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Component:
    name: str
    node_id: str
    bindings: tuple[str, ...]
    min_items: int = 1
    needs_scores: bool = False
    plays_selection: bool = False

    def supports(self, count: int, scored: bool) -> bool:
        return count >= self.min_items and (scored or not self.needs_scores)

    def express(self) -> str:
        return f"{self.node_id} = {self.name}({', '.join(self.bindings)})"


_SELECT = ("$/results", "$/selection")
CATALOG = {
    "grid": Component("VideoGrid", "scene_grid", _SELECT, min_items=2, plays_selection=True),
    "list": Component("VideoResultList", "result_list", _SELECT),
    "player": Component("VideoPlayer", "player", ("$/selection",), plays_selection=True),
    "metrics": Component("VideoMetrics", "metrics", _SELECT, min_items=2),
    "chart": Component("VideoScoreChart", "score_chart", _SELECT, needs_scores=True),
}


def plan_rows(
    *, count: int, scored: bool, overview: bool, compare: bool, comparable: bool = False
) -> Sequence[Sequence[str]]:
    if not count:
        return []
    selector = "grid" if overview and CATALOG["grid"].supports(count, scored) else "list"
    main = [selector]
    if not CATALOG[selector].plays_selection:
        main.append("player")
    rows = [main]
    if compare and count > 1 and CATALOG["chart"].supports(count, scored):
        rows.insert(0, ["chart"])
    if comparable and CATALOG["metrics"].supports(count, scored):
        rows.append(["metrics"])
    return rows
