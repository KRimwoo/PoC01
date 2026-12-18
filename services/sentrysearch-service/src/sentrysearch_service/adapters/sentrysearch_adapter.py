"""SentrySearch 모듈 사용 지점 (ADR-002). 이 파일만 `sentrysearch`를 import한다.

사용하는 공개 API: embedder.get_embedder/reset_embedder, store.SentryStore, search.search_footage,
highlights.rank_highlights,
chunker.chunk_video/preprocess_chunk/is_still_frame_chunk. `_`로 시작하는 내부 함수는 쓰지 않는다.
SentrySearch CLI는 쓰지 않는다: DB 경로를 지정할 수 없고(~/.sentrysearch/db)
~/.sentrysearch/.env를 읽기 때문이다. SentrySearch에는 타입 정보가 없어 아래 Protocol로 쓰는 범위만 고정한다.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol, cast

from sentrysearch_service.adapters import packaged_ffmpeg
from sentrysearch_service.domain.config import SentrySearchEmbeddingConfig
from sentrysearch_service.domain.index_manifest import (
    INDEX_MANIFEST_VERSION,
    IndexedItem,
    IndexManifest,
    IndexMismatchError,
    check_identity,
    expected_identity,
    manifest_path,
)
from sentrysearch_service.domain.media import MediaManifest
from sentrysearch_service.domain.search import IndexInfo, ProviderInfo, SearchBackendError, SearchHit

# 이 어댑터가 지원하는 backend. 나머지는 명시적으로 거부한다(확인 전 가정 금지).
# mlx: macOS에서 실측 검증. local: Linux CUDA(torch) 배포 묶음용 (ADR-021).
# local의 실제 GPU 장비 검증은 단계 4에서 한다.
SUPPORTED_BACKENDS = frozenset({"mlx", "local"})
_QUANTIZE: dict[str, bool | None] = {"auto": None, "true": True, "false": False}
_SMALL_FILE_BYTES = 32 * 1024 * 1024


# SentrySearch(고정 commit)가 쓰는 ffprobe 호출 두 가지만 답한다:
#   -print_format json -show_format <파일> → {"format": {"duration": ...}}
#   -v error -show_format <파일>           → [FORMAT] 블록 (오류 진단용)
_FFPROBE_SHIM = """#!{python} -I
import json, sys
import av
path = sys.argv[-1]
try:
    with av.open(path, "r", options={{"probesize": "52428800", "analyzeduration": "30000000"}}) as c:
        dur = c.duration / av.time_base if c.duration else None
        if dur is None and c.streams.video and c.streams.video[0].duration:
            s = c.streams.video[0]
            dur = float(s.duration * s.time_base)
except Exception as exc:
    print(f"{{path}}: {{exc}}", file=sys.stderr)
    sys.exit(1)
if dur is None:
    print(f"{{path}}: duration unknown", file=sys.stderr)
    sys.exit(1)
if "json" in sys.argv:
    print(json.dumps({{"format": {{"filename": path, "duration": f"{{dur:.6f}}"}}}}))
else:
    print(f"[FORMAT]\\nfilename={{path}}\\nduration={{dur:.6f}}\\n[/FORMAT]")
"""


def _write_atomic(path: Path, text: str, mode: int) -> None:
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    tmp = path.with_name(f".{path.name}-{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(mode)
    tmp.replace(path)


def local_collection_key(model: str) -> str:
    """local backend 모델 경로 → ChromaDB collection 이름에 쓸 수 있는 키(폴더 이름, 허용 문자만)."""
    name = re.sub(r"[^A-Za-z0-9._-]", "-", Path(model).name)
    key = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", name)[:200]
    if not key:
        raise SearchBackendError(f"모델 폴더 이름으로 인덱스 이름을 만들 수 없다: {model}")
    return key


class _Embedder(Protocol):
    def embed_video_chunk(self, chunk_path: str) -> list[float]: ...


class _Collection(Protocol):
    @property
    def name(self) -> str: ...

    def count(self) -> int: ...

    def get(self, *, include: list[str]) -> dict[str, Any]: ...


class _Store(Protocol):
    @property
    def collection(self) -> _Collection: ...

    def make_chunk_id(self, source_file: str, start_time: float) -> str: ...

    def has_chunk(self, chunk_id: str) -> bool: ...

    def add_chunk(self, chunk_id: str, embedding: list[float], metadata: dict[str, Any]) -> None: ...

    def remove_file(self, source_file: str) -> int: ...


@dataclass(frozen=True)
class _SentrySearch:
    """SentrySearch 모듈 핸들. import는 prepare_environment 뒤에만 한다(PATH·오프라인 설정이 먼저)."""

    chunker: ModuleType
    embedder: ModuleType
    store: ModuleType
    search: ModuleType
    highlights: ModuleType

    @classmethod
    def load(cls) -> _SentrySearch:
        try:
            mods = [
                importlib.import_module(f"sentrysearch.{n}")
                for n in ("chunker", "embedder", "store", "search", "highlights")
            ]
        except ImportError as exc:
            msg = f"sentrysearch를 불러올 수 없다 (uv sync --extra mlx | --extra cuda): {exc}"
            raise EngineSetupError(msg) from exc
        return cls(*mods)

    def get_embedder(self, backend: str, model: str, dimensions: int, quantize: str) -> _Embedder:
        if backend == "local":
            embedder = self.embedder.get_embedder(
                backend, model=model, dimensions=dimensions, quantize=_QUANTIZE[quantize]
            )
        else:
            embedder = self.embedder.get_embedder(backend, model=model, dimensions=dimensions)
        return cast(_Embedder, embedder)

    def reset_embedder(self) -> None:
        self.embedder.reset_embedder()

    def open_store(self, db_path: Path, backend: str, model: str) -> _Store:
        # SentrySearch는 local backend의 model 값을
        # collection 이름(dashcam_chunks_local_<model>)에 그대로 넣는다.
        # 모델 폴더 경로를 넘기면 '/' 때문에 ChromaDB 이름 규칙([a-zA-Z0-9._-], 3~512자)을 어겨 실패한다.
        # mlx backend처럼 폴더 이름만 쓴다.
        key = local_collection_key(model) if backend == "local" else model
        return cast(_Store, self.store.SentryStore(db_path=db_path, backend=backend, model=key))

    def chunk_video(self, path: Path, duration: int, overlap: int) -> list[dict[str, Any]]:
        return cast(
            list[dict[str, Any]],
            self.chunker.chunk_video(str(path), chunk_duration=duration, overlap=overlap),
        )

    def is_still(self, chunk_path: str) -> bool:
        return bool(self.chunker.is_still_frame_chunk(chunk_path))

    def preprocess(self, chunk_path: str, height: int, fps: int) -> str:
        return str(self.chunker.preprocess_chunk(chunk_path, target_resolution=height, target_fps=fps))

    def search_footage(
        self, query: str, store: _Store | _SelectedStore, n_results: int
    ) -> list[dict[str, Any]]:
        return cast(list[dict[str, Any]], self.search.search_footage(query, store, n_results=n_results))


class _SelectedStore:
    """Request-local SDK view. Chroma filters before nearest-neighbour ranking and highlights."""

    def __init__(self, store: _Store, files: list[str], count: int) -> None:
        self._base: Any = store.collection
        self._where = {"source_file": {"$in": files}}
        self._count = count
        self.collection = self

    def get(self, *, include: list[str]) -> dict[str, Any]:
        return cast(dict[str, Any], self._base.get(where=self._where, include=include))

    def search(
        self, embedding: list[float], *, n_results: int, include_embeddings: bool
    ) -> list[dict[str, Any]]:
        include = ["metadatas", "distances"]
        if include_embeddings:
            include.append("embeddings")
        data = self._base.query(
            query_embeddings=[embedding],
            where=self._where,
            n_results=min(n_results, self._count),
            include=include,
        )
        hits: list[dict[str, Any]] = []
        for i, meta in enumerate(data["metadatas"][0]):
            hit = dict(meta, score=1.0 - data["distances"][0][i])
            if include_embeddings:
                hit["embedding"] = data["embeddings"][0][i]
            hits.append(hit)
        return hits


class EngineSetupError(RuntimeError):
    """SentrySearch 실행 환경·인덱스 준비 실패 (기동 실패)."""


# --- 프로세스 환경 -------------------------------------------------------------


def prepare_environment(config: SentrySearchEmbeddingConfig) -> None:
    """SentrySearch를 import하기 전에 호출한다.

    프로세스 전역 환경을 바꾼다(서비스 프로세스 1개 = Provider 1개).
    """
    if config.backend not in SUPPORTED_BACKENDS:
        supported = sorted(SUPPORTED_BACKENDS)
        raise EngineSetupError(
            f"backend={config.backend}는 아직 이 어댑터에서 검증하지 않았다 (지원: {supported})."
        )
    # SentrySearch는 PATH의 ffmpeg를 먼저 쓴다. 패키지 ffmpeg만 쓰도록 PATH 맨 앞에 둔다 (ADR-009).
    bin_dir = Path(tempfile.gettempdir()) / f"sentrysearch-service-bin-{os.getuid()}"
    bin_dir.mkdir(mode=0o700, exist_ok=True)
    link = bin_dir / "ffmpeg"
    target = packaged_ffmpeg.ffmpeg_executable()
    if not (link.is_symlink() and os.readlink(link) == target):
        tmp = bin_dir / f".ffmpeg-{os.getpid()}"
        tmp.unlink(missing_ok=True)
        tmp.symlink_to(target)
        tmp.replace(link)
    # SentrySearch는 PATH에 ffprobe가 있으면 그것으로 길이를 읽는다.
    # 시스템 ffprobe(버전 제각각)가 쓰이지 않도록 같은 폴더에 패키지 PyAV로 길이만 답하는 ffprobe를 둔다.
    _write_atomic(bin_dir / "ffprobe", _FFPROBE_SHIM.format(python=sys.executable), mode=0o700)
    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
    if shutil.which("ffmpeg") != str(link) or shutil.which("ffprobe") != str(bin_dir / "ffprobe"):
        raise EngineSetupError("패키지 ffmpeg/ffprobe를 PATH 맨 앞에 둘 수 없다.")
    # 외부 접속 차단: 모델은 로컬 경로에서만 읽고, 원격 텔레메트리는 끈다.
    os.environ["ANONYMIZED_TELEMETRY"] = "False"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if config.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    if config.cuda_visible_devices is not None:
        os.environ["CUDA_VISIBLE_DEVICES"] = config.cuda_visible_devices
    if config.backend == "local":
        # qwen-vl-utils는 torchcodec이 설치되어 있으면 먼저 쓰고,
        # 실패하면 경고만 남기고 torchvision으로 바꾼다.
        # SentrySearch(526c9d0)의 torch 2.6 조합에서는 torchvision(PyAV)만 확인된 경로이므로 명시한다.
        os.environ["FORCE_QWENVL_VIDEO_READER"] = "torchvision"


def actual_device(backend: str) -> str:
    """실제로 쓰는 연산 장치. local은 SentrySearch LocalEmbedder와 같은 순서(cuda → mps → cpu)로 판정한다."""
    if backend == "mlx":
        return "metal"
    try:
        torch = importlib.import_module("torch")
    except ImportError as exc:
        raise EngineSetupError(f"torch를 불러올 수 없다 (uv sync --extra cuda): {exc}") from exc
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def check_device(config: SentrySearchEmbeddingConfig) -> str:
    """expectedDevice는 선택이 아니라 검증 조건이다: GPU를 기대했는데 CPU로 조용히 도는 것을 막는다."""
    device = actual_device(config.backend)
    if config.backend == "local" and config.expected_device not in ("any", device):
        raise EngineSetupError(f"expectedDevice={config.expected_device}인데 실제 장치는 {device}다.")
    return device


def sentrysearch_commit() -> str:
    """설치된 SentrySearch의 git commit (uv가 기록한 direct_url.json). 없으면 기동 실패."""
    try:
        raw = importlib.metadata.distribution("sentrysearch").read_text("direct_url.json")
    except importlib.metadata.PackageNotFoundError as exc:
        raise EngineSetupError("sentrysearch 패키지가 없다 (uv sync --extra mlx | --extra cuda).") from exc
    data: object = json.loads(raw or "{}")
    vcs: object = cast(dict[str, object], data).get("vcs_info") if isinstance(data, dict) else None
    commit = cast(dict[str, object], vcs).get("commit_id") if isinstance(vcs, dict) else None
    if not isinstance(commit, str) or not commit:
        raise EngineSetupError("sentrysearch 설치 정보에 git commit이 없다 (commit 고정 설치가 필요하다).")
    return commit


@dataclass(frozen=True)
class ModelRef:
    path: Path
    name: str
    fingerprint: str


def resolve_model(config: SentrySearchEmbeddingConfig) -> ModelRef:
    """모델은 로컬 디렉터리로만 받는다. 별칭·원격 저장소 이름은 거부한다(내려받기 없음, ADR-006)."""
    path = Path(config.model).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise EngineSetupError(f"model은 로컬 모델 디렉터리의 절대 경로여야 한다: {config.model}")
    return ModelRef(path=path, name=path.name, fingerprint=model_fingerprint(path))


def model_fingerprint(path: Path) -> str:
    """모델 디렉터리 지문: 모든 파일의 상대 경로·크기와 작은 파일(설정·토크나이저)의 내용.

    큰 가중치 파일은 크기로만 본다(매 기동마다 GB 단위를 해시하지 않기 위해).
    """
    digest = hashlib.sha256()
    for file in sorted(
        p for p in path.rglob("*") if p.is_file() and ".cache" not in p.relative_to(path).parts
    ):
        size = file.stat().st_size
        digest.update(f"{file.relative_to(path).as_posix()}\0{size}\0".encode())
        if size <= _SMALL_FILE_BYTES:
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    return f"sha256:{digest.hexdigest()}"


# --- 수집 manifest 연결 -------------------------------------------------------


@dataclass(frozen=True)
class MediaCatalog:
    manifest: MediaManifest
    index_files: dict[str, Path]  # sourceRef → 인덱스용 파일 절대 경로

    @classmethod
    def load(cls, config: SentrySearchEmbeddingConfig) -> MediaCatalog:
        try:
            manifest = MediaManifest.model_validate_json(config.media.manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EngineSetupError(f"수집 manifest를 읽을 수 없다 (scripts/ingest-media.sh): {exc}") from exc
        roots = {"source": config.media.source_root.resolve(), "work": config.media.work_root.resolve()}
        files: dict[str, Path] = {}
        for item in manifest.items:
            root = roots[item.index.root]
            path = (root / item.index.ref).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise EngineSetupError(
                    f"인덱스용 파일이 없다: {item.source_ref} → {item.index.root}/{item.index.ref}"
                )
            files[item.source_ref] = path
        return cls(manifest=manifest, index_files=files)

    def source_ref_for(self) -> dict[str, str]:
        return {str(path): ref for ref, path in self.index_files.items()}


# --- 인덱스 -------------------------------------------------------------------


def read_index_manifest(db_path: Path) -> IndexManifest | None:
    path = manifest_path(db_path)
    if not path.is_file():
        return None
    return IndexManifest.model_validate_json(path.read_text(encoding="utf-8"))


def _write_index_manifest(db_path: Path, manifest: IndexManifest) -> None:
    path = manifest_path(db_path)
    tmp = path.with_suffix(".json.part")
    tmp.write_text(manifest.model_dump_json(by_alias=True, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@dataclass
class IndexReport:
    indexed_chunks: int
    reused_chunks: int
    skipped_still: int
    removed_files: int


def build_index(
    config: SentrySearchEmbeddingConfig, *, rebuild: bool, log: Callable[[str], None]
) -> IndexReport:
    """수집 manifest의 인덱스용 파일을 청크로 나눠 임베딩한다. 같은 조건이면 이미 있는 청크는 재사용한다."""
    prepare_environment(config)
    ss = _SentrySearch.load()
    commit = sentrysearch_commit()
    model = resolve_model(config)
    identity = expected_identity(
        config, model_name=model.name, model_fingerprint=model.fingerprint, commit=commit
    )
    media = MediaCatalog.load(config)

    if config.chunking_by_source.keys() - media.index_files.keys():
        raise EngineSetupError("구간 설정에 수집 목록에 없는 영상이 있습니다.")
    settings = (config.chunking, *config.chunking_by_source.values())
    if any(c.overlap_sec >= c.chunk_duration_sec for c in settings):
        raise EngineSetupError("겹침 길이는 구간 길이보다 짧아야 합니다.")
    previous = read_index_manifest(config.db_path)
    if previous is not None:
        try:
            check_identity(previous, identity)
        except IndexMismatchError:
            if not rebuild:
                raise
            log(f"REBUILD: 조건이 바뀐 인덱스를 지운다 ({config.db_path})")
            shutil.rmtree(config.db_path)
    elif rebuild and config.db_path.exists():
        shutil.rmtree(config.db_path)

    check_device(config)
    embedder = ss.get_embedder(config.backend, str(model.path), identity.dimensions, config.quantize)
    store = ss.open_store(config.db_path, config.backend, str(model.path))
    report = IndexReport(indexed_chunks=0, reused_chunks=0, skipped_still=0, removed_files=0)
    items: list[IndexedItem] = []
    try:
        wanted = {str(p) for p in media.index_files.values()}
        for stored in _stored_source_files(store):
            if stored not in wanted:
                report.removed_files += 1
                log(f"DROP {stored}")
                store.remove_file(stored)

        files = sorted(media.index_files.items())
        started = time.monotonic()
        for file_no, (source_ref, path) in enumerate(files, 1):
            chunking = config.chunking_by_source.get(source_ref, config.chunking)
            chunks = ss.chunk_video(path, chunking.chunk_duration_sec, chunking.overlap_sec)
            stored_chunks = still = 0
            try:
                for n, chunk in enumerate(chunks, 1):
                    chunk_id = store.make_chunk_id(str(path), chunk["start_time"])
                    if store.has_chunk(chunk_id):
                        report.reused_chunks += 1
                        stored_chunks += 1
                        continue
                    if chunking.skip_still and ss.is_still(chunk["chunk_path"]):
                        still += 1
                        continue
                    embed_path = str(chunk["chunk_path"])
                    if chunking.preprocess:
                        embed_path = ss.preprocess(embed_path, chunking.target_height, chunking.target_fps)
                    chunk_started = time.monotonic()
                    vector = embedder.embed_video_chunk(embed_path)
                    log(
                        f"EMBED 파일 {file_no}/{len(files)} {source_ref} 청크 {n}/{len(chunks)} "
                        f"({chunk['start_time']:.0f}s~) {time.monotonic() - chunk_started:.1f}s, "
                        f"누적 {(time.monotonic() - started) / 60:.1f}분"
                    )
                    store.add_chunk(
                        chunk_id,
                        vector,
                        {
                            "source_file": str(path),
                            "start_time": chunk["start_time"],
                            "end_time": chunk["end_time"],
                        },
                    )
                    report.indexed_chunks += 1
                    stored_chunks += 1
            finally:
                if chunks:
                    shutil.rmtree(Path(chunks[0]["chunk_path"]).parent, ignore_errors=True)
            report.skipped_still += still
            items.append(
                IndexedItem(
                    source_ref=source_ref,
                    index_ref=f"{_root_of(media, source_ref)}/{_ref_of(media, source_ref)}",
                    chunks=stored_chunks,
                    skipped_still=still,
                )
            )

        _write_index_manifest(
            config.db_path,
            IndexManifest(
                version=INDEX_MANIFEST_VERSION,
                identity=identity,
                collection=store.collection.name,
                media_config_sha256=media.manifest.config_sha256,
                generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
                items=items,
            ),
        )
    finally:
        ss.reset_embedder()
    return report


def _root_of(media: MediaCatalog, source_ref: str) -> str:
    return next(i.index.root for i in media.manifest.items if i.source_ref == source_ref)


def _ref_of(media: MediaCatalog, source_ref: str) -> str:
    return next(i.index.ref for i in media.manifest.items if i.source_ref == source_ref)


def _stored_source_files(store: _Store) -> Iterator[str]:
    got = store.collection.get(include=["metadatas"])
    metas = cast(list[object], got.get("metadatas") or [])
    seen: set[str] = set()
    for meta in metas:
        value = cast(dict[str, object], meta).get("source_file") if isinstance(meta, dict) else None
        if isinstance(value, str) and value not in seen:
            seen.add(value)
            yield value


# --- 검색 Provider ------------------------------------------------------------


class SentrySearchProvider:
    """기동 시 모델 로딩·인덱스 검증·warmup을 끝낸다.

    하나라도 실패하면 EngineSetupError (ARCHITECTURE §4.1).
    """

    def __init__(self, config: SentrySearchEmbeddingConfig) -> None:
        prepare_environment(config)
        self._ss = _SentrySearch.load()
        self._config = config
        self._commit = sentrysearch_commit()
        self._model = resolve_model(config)
        identity = expected_identity(
            config,
            model_name=self._model.name,
            model_fingerprint=self._model.fingerprint,
            commit=self._commit,
        )
        stored = read_index_manifest(config.db_path)
        if stored is None:
            raise EngineSetupError(f"인덱스가 없다: {config.db_path} (scripts/index-media.sh로 만든다)")
        try:
            check_identity(stored, identity)
        except IndexMismatchError as exc:
            raise EngineSetupError(str(exc)) from exc
        media = MediaCatalog.load(config)
        if stored.media_config_sha256 != media.manifest.config_sha256 or {
            i.source_ref for i in stored.items
        } != set(media.index_files):
            raise EngineSetupError(
                "수집 결과가 인덱스 이후 바뀌었다. scripts/index-media.sh로 다시 인덱싱해야 한다."
            )
        self._manifest = stored
        self._source_refs = media.source_ref_for()
        self._durations = {i.source_ref: i.probe.duration_sec for i in media.manifest.items}

        self._device = check_device(config)
        self._ss.get_embedder(config.backend, str(self._model.path), identity.dimensions, config.quantize)
        self._store = self._ss.open_store(config.db_path, config.backend, str(self._model.path))
        if self._store.collection.count() == 0:
            raise EngineSetupError("인덱스 컬렉션이 비어 있다.")
        self._index = IndexInfo(
            backend=config.backend, model=self._model.name, collection=self._store.collection.name
        )
        self.search_text("warmup", 1)  # 모델 로딩·Metal 초기화를 기동 시점으로 당긴다.

    def info(self) -> ProviderInfo:
        m = self._manifest
        return ProviderInfo(
            provider="sentrysearch",
            backend=self._config.backend,
            model=self._model.name,
            model_fingerprint=self._model.fingerprint,
            device=self._device,
            dimensions=m.identity.dimensions,
            quantize=self._config.quantize,
            collection=self._index.collection,
            index_manifest={
                "version": m.version,
                "generatedAt": m.generated_at,
                "chunking": m.identity.chunking.model_dump(by_alias=True),
                "items": len(m.items),
                "chunks": sum(i.chunks for i in m.items),
                "chunksByVideo": {
                    hashlib.sha256(i.source_ref.encode()).hexdigest()[:16]: i.chunks for i in m.items
                },
            },
            sentrysearch_commit=self._commit,
        )

    def index(self) -> IndexInfo:
        return self._index

    def search_text(
        self, query: str, top_k: int, *, highlights: bool = False, sources: frozenset[str] | None = None
    ) -> list[SearchHit]:
        try:
            store: _Store | _SelectedStore = self._store
            if sources is not None:
                files = [path for path, ref in self._source_refs.items() if ref in sources]
                count = sum(i.chunks for i in self._manifest.items if i.source_ref in sources)
                if not files or not count:
                    return []
                store = _SelectedStore(self._store, files, count)
            if highlights:
                raw = self._ss.highlights.rank_highlights(
                    store, count=top_k, method="knn", neighbors=10, dedupe_threshold=0.9
                )
            else:
                raw = self._ss.search_footage(query, store, top_k)
        except Exception as exc:  # SentrySearch·chromadb·MLX 내부 오류는 한 종류로 보고한다.
            raise SearchBackendError(f"SentrySearch 검색 실패: {type(exc).__name__}") from exc
        hits: list[SearchHit] = []
        for r in raw:
            source_ref = self._source_refs.get(str(r["source_file"]))
            if source_ref is None:
                # 다른 영상으로 바꾸지 않는다 (CLAUDE.md §5). 인덱스와 수집 결과가 어긋난 상태다.
                raise SearchBackendError("인덱스에 수집 manifest에 없는 영상이 있다. 재인덱싱이 필요하다.")
            # 마지막 청크는 영상 끝을 넘을 수 있다. 수집 시 측정한 길이로 자른다.
            end = min(float(r["end_time"]), self._durations[source_ref])
            hits.append(
                SearchHit(
                    source_ref=source_ref,
                    start_sec=float(r["start_time"]),
                    end_sec=end,
                    score=round(float(r["similarity_score"]), 4),
                )
            )
        return hits
