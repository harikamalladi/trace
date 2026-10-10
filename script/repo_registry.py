"""
Phase 13: in-memory registry of indexed repos. Indexing (walking every
file, chunking, embedding) is the expensive part — once done for a repo,
keep the result (all its chunks, a BM25 index built from them, and its
Chroma collection) in memory so answering a question doesn't repeat it.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from chunk_code import Chunk
from hybrid_retrieval import build_bm25_index
from indexer import IndexProgress, index_repo
from vector_store import get_collection


@dataclass
class RepoIndex:
    repo_name: str
    repo_path: Path
    chunks: list[Chunk]
    bm25_index: object
    collection: object
    progress: IndexProgress


_registry: dict[str, RepoIndex] = {}


def build_repo_index(
    repo_path: Path,
    repo_name: str,
    client,
    progress_cb: Optional[Callable[[IndexProgress], None]] = None,
) -> RepoIndex:
    """Index a repo (cache-aware — see index_chunks) and store the
    result in the in-memory registry, replacing any previous entry for
    this repo_name."""
    collection = get_collection(repo_name)
    chunks, progress = index_repo(repo_path, repo_name, client, collection, progress_cb=progress_cb)
    bm25_index = build_bm25_index(chunks)

    repo_index = RepoIndex(
        repo_name=repo_name,
        repo_path=repo_path,
        chunks=chunks,
        bm25_index=bm25_index,
        collection=collection,
        progress=progress,
    )
    _registry[repo_name] = repo_index
    return repo_index


def get_repo_index(repo_name: str) -> Optional[RepoIndex]:
    return _registry.get(repo_name)


def list_repo_names() -> list[str]:
    return list(_registry.keys())
