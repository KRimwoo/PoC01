from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from poc_common.egress import EgressPolicy

from a2ui_service.adapters.config_loader import load_llm_config
from a2ui_service.main import Settings, create_app

REPO = Path(__file__).resolve().parents[3]
LLM_CONFIG_DIR = REPO / "config" / "llm"
VIDEO_CATALOG = REPO / "catalogs" / "video" / "v1" / "catalog.json"
BASIC_CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
VIDEO_CATALOG_ID = "https://catalogs.sentrysearchpoc.invalid/video/v1/catalog.json"
CAPABILITIES = {"1.0": {"supportedCatalogIds": [BASIC_CATALOG_ID, VIDEO_CATALOG_ID]}}


def settings_for(config: Path, mode: str = "local-only") -> Callable[[], Settings]:
    def load() -> Settings:
        return Settings(
            llm=load_llm_config(config),
            policy=EgressPolicy.from_env({"AI_EGRESS_POLICY": mode}),
            catalog_files=[VIDEO_CATALOG],
        )

    return load


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings_for(LLM_CONFIG_DIR / "mock.yaml"))) as c:
        yield c


def results(n: int = 2) -> list[dict[str, object]]:
    return [
        {
            "matchRef": f"mr_{i:032x}",
            "title": f"clip-{i}.webm",
            "startSec": 1.5 * i,
            "endSec": 1.5 * i + 4,
            "score": round(0.9 - 0.1 * i, 2),
            "rank": i + 1,
        }
        for i in range(n)
    ]


def compose_body(n: int = 2, *, strategy: str = "baseline", max_attempts: int = 2) -> dict[str, object]:
    return {
        "surfaceId": "result-g1",
        "task": "video.search.v1",
        "query": "착륙 장면",
        "results": results(n),
        "priorMessages": [],
        "rendererCapabilities": CAPABILITIES,
        "options": {"format": "express", "maxAttempts": max_attempts, "strategy": strategy},
    }
