from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from poc_common.egress import EgressPolicy

from sentrysearch_service.adapters.config_loader import load_embedding_config
from sentrysearch_service.domain.config import EmbeddingConfig
from sentrysearch_service.main import create_app

REPO = Path(__file__).resolve().parents[3]
MOCK_CONFIG = REPO / "config" / "embedding" / "mock.yaml"

Loader = Callable[[], tuple[EmbeddingConfig, EgressPolicy]]


def loader_for(path: Path, mode: str = "local-only") -> Loader:
    def load() -> tuple[EmbeddingConfig, EgressPolicy]:
        return load_embedding_config(path), EgressPolicy.from_env({"AI_EGRESS_POLICY": mode})

    return load


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(loader_for(MOCK_CONFIG))) as c:
        yield c
