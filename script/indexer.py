"""
Phase 13: index an entire repo, not just one named file the caller
already knows about. Walks a bounded set of .py files, chunks each one,
and embeds/stores everything into one repo-scoped Chroma collection —
the piece that makes "ask anything about this repo" possible.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from chunk_code import Chunk, extract_chunks
from vector_store import index_chunks, prune_stale

MAX_INDEX_FILES = 40
MAX_INDEX_BYTES = 2_000_000  # ~2MB total source, keeps one "add repo" well
# under Gemini's free-tier embed_content rate limit even with many chunks/file
# docs_src: FastAPI keeps ~500 tutorial snippets there. Sorted
# alphabetically it comes before fastapi/, so it used to fill the whole
# 40-file budget and the real library never got indexed.
SKIP_DIRS = {
    "tests", "test", "docs", "docs_src", "examples", "build", "dist",
    ".git", "__pycache__", "venv", ".venv", "node_modules",
}


@dataclass
class IndexProgress:
    repo_name: str
    status: str  # "cloning" | "indexing" | "done" | "error"
    files_total: int
    files_done: int
    chunks_embedded: int
    chunks_cached: int
    current_file: Optional[str] = None
    error: Optional[str] = None
    # Every file that was NOT indexed, with the reason, e.g.
    # {"file": "pkg/utils.py", "reason": "over the 40-file limit"}.
    # Indexing still finishes, but nothing is dropped without a record.
    skipped: list[dict] = field(default_factory=list)


def discover_files(
    repo_path: Path,
    max_files: int = MAX_INDEX_FILES,
    max_bytes: int = MAX_INDEX_BYTES,
) -> tuple[list[Path], list[Path]]:
    """Find up to max_files .py files under repo_path, skipping common
    non-source directories, stopping once the total size cap is hit.
    Sorted for determinism — repeated runs pick the same files, which
    keeps caching (Phase 7) effective instead of indexing a random
    subset each time.

    Returns (selected, left_out): left_out is every source file the caps
    excluded, so the caller can report them instead of hiding them."""
    candidates = sorted(
        p
        for p in repo_path.rglob("*.py")
        if not any(part in SKIP_DIRS for part in p.relative_to(repo_path).parts)
    )

    selected = []
    total_bytes = 0
    for i, path in enumerate(candidates):
        if len(selected) >= max_files:
            return selected, candidates[i:]
        size = path.stat().st_size
        if selected and total_bytes + size > max_bytes:
            return selected, candidates[i:]
        selected.append(path)
        total_bytes += size

    return selected, []


def _rel(path: Path, repo_path: Path) -> str:
    return str(path.relative_to(repo_path))


def index_repo(
    repo_path: Path,
    repo_name: str,
    client,
    collection,
    progress_cb: Optional[Callable[[IndexProgress], None]] = None,
) -> tuple[list[Chunk], IndexProgress]:
    """Chunk + embed + store every discovered file into the given
    (already repo-scoped) Chroma collection. Returns the full flat list
    of Chunks across every indexed file — needed later to build a BM25
    index over the whole repo, not just one file — plus the final
    progress summary."""
    files, left_out = discover_files(repo_path)
    all_chunks: list[Chunk] = []

    progress = IndexProgress(
        repo_name=repo_name,
        status="indexing",
        files_total=len(files),
        files_done=0,
        chunks_embedded=0,
        chunks_cached=0,
        skipped=[
            {"file": _rel(p, repo_path), "reason": f"over the {MAX_INDEX_FILES}-file / size limit"}
            for p in left_out
        ],
    )

    for file_path in files:
        progress.current_file = str(file_path)
        if progress_cb:
            progress_cb(progress)

        try:
            source = file_path.read_text()
            file_chunks = extract_chunks(source, file_path=str(file_path))
        except (UnicodeDecodeError, OSError, SyntaxError) as e:
            # One bad file shouldn't sink the whole repo, but it must be
            # visible: it goes into progress.skipped with the reason.
            progress.skipped.append({"file": _rel(file_path, repo_path), "reason": f"{type(e).__name__}: {e}"})
            progress.files_done += 1
            continue

        embedded, cached = index_chunks(collection, file_chunks, client, str(file_path))

        all_chunks.extend(file_chunks)
        progress.chunks_embedded += embedded
        progress.chunks_cached += cached
        progress.files_done += 1

        if progress_cb:
            progress_cb(progress)

    pruned = prune_stale(collection, all_chunks)
    if pruned:
        print(f"  removed {pruned} stale embeddings from {repo_name}'s collection")

    progress.status = "done"
    progress.current_file = None
    if progress_cb:
        progress_cb(progress)

    return all_chunks, progress


if __name__ == "__main__":
    import os

    from dotenv import load_dotenv
    from google import genai

    from paths import TARGET_REPOS_DIR
    from vector_store import get_collection

    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    repo_name = "markupsafe"
    repo_path = TARGET_REPOS_DIR / repo_name
    collection = get_collection(repo_name)

    def print_progress(p: IndexProgress) -> None:
        current = p.current_file or "(done)"
        print(f"[{p.files_done}/{p.files_total}] {current} "
              f"— embedded={p.chunks_embedded}, cached={p.chunks_cached}")

    chunks, final = index_repo(repo_path, repo_name, client, collection, progress_cb=print_progress)

    print(f"\nTotal chunks across repo: {len(chunks)}")
    print(f"Files touched: {len({c.file for c in chunks})}")
    print(f"Files skipped: {len(final.skipped)}")
    for s in final.skipped:
        print(f"  {s['file']}: {s['reason']}")
