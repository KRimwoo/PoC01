import pytest

from sentrysearch_service.domain.config import ChunkingConfig
from sentrysearch_service.domain.index_manifest import (
    IndexIdentity,
    IndexManifest,
    IndexMismatchError,
    check_identity,
)

CHUNKING = ChunkingConfig(
    chunk_duration_sec=30, overlap_sec=5, preprocess=True, target_height=480, target_fps=5, skip_still=True
)
IDENTITY = IndexIdentity(
    backend="mlx",
    model_name="m",
    model_fingerprint="sha256:aa",
    dimensions=768,
    quantize="false",
    chunking=CHUNKING,
    sentrysearch_commit="526c9d0",
)


def stored(identity: IndexIdentity, version: int = 1) -> IndexManifest:
    return IndexManifest(
        version=version,
        identity=identity,
        collection="c",
        media_config_sha256="x",
        generated_at="2026-12-14T00:00:00+00:00",
        items=[],
    )


def test_same_identity_passes() -> None:
    check_identity(stored(IDENTITY), IDENTITY)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"model_fingerprint": "sha256:bb"}, "modelFingerprint"),
        ({"dimensions": 1024}, "dimensions"),
        ({"chunking": CHUNKING.model_copy(update={"overlap_sec": 0})}, "chunking"),
        ({"sentrysearch_commit": "other"}, "sentrysearchCommit"),
    ],
)
def test_any_difference_requires_reindex(change: dict[str, object], field: str) -> None:
    with pytest.raises(IndexMismatchError, match=field):
        check_identity(stored(IDENTITY), IDENTITY.model_copy(update=change))


def test_unknown_version_is_rejected() -> None:
    with pytest.raises(IndexMismatchError, match="버전"):
        check_identity(stored(IDENTITY, version=2), IDENTITY)


def test_per_video_chunking_changes_require_reindex() -> None:
    short = CHUNKING.model_copy(update={"chunk_duration_sec": 2, "overlap_sec": 0})
    new = IDENTITY.model_copy(update={"chunking_by_source": {"clip.mp4": short}})
    with pytest.raises(IndexMismatchError, match="chunkingBySource"):
        check_identity(stored(IDENTITY), new)
    check_identity(stored(new), new)
