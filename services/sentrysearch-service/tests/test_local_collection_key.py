"""local backend 인덱스 이름: 모델 폴더 경로를 ChromaDB collection 이름 규칙에 맞춘다."""

import importlib
from pathlib import Path
from typing import Any

import pytest
from chromadb.errors import InvalidArgumentError

from sentrysearch_service.adapters.sentrysearch_adapter import local_collection_key
from sentrysearch_service.domain.search import SearchBackendError

MODEL = "/home/user/models/Qwen3-VL-Embedding-2B"
SentryStore: Any = importlib.import_module("sentrysearch.store").SentryStore  # 타입 스텁 없음


def test_model_path_becomes_valid_collection_name(tmp_path: Path) -> None:
    store = SentryStore(db_path=tmp_path / "db", backend="local", model=local_collection_key(MODEL))
    assert store.collection.name == "dashcam_chunks_local_Qwen3-VL-Embedding-2B"
    assert local_collection_key("/m/Qwen3 VL (2B)/") == "Qwen3-VL--2B"


def test_raw_model_path_is_rejected_by_chroma(tmp_path: Path) -> None:
    # 이 수정 전의 동작: 경로를 그대로 넘기면 ChromaDB가 이름 규칙 위반으로 거부한다.
    with pytest.raises(InvalidArgumentError, match="3-512"):
        SentryStore(db_path=tmp_path / "db", backend="local", model=MODEL)


def test_unusable_folder_name_fails() -> None:
    with pytest.raises(SearchBackendError):
        local_collection_key("/models/___/")
