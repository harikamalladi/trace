"""
Phase 15: process-wide state for the API layer — the shared Gemini
client every request reuses instead of creating a new one per call,
and each known repo's live indexing progress (so POST /repos can
return immediately while indexing continues in the background, and
GET /repos/{name}/status can be polled for live updates).
"""

import os
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from google import genai

from script.indexer import IndexProgress
from script.paths import TARGET_REPOS_DIR
from script.repo_manager import clone_repo, repo_name_from_url
from script.repo_registry import build_repo_index
from script.vector_store import get_collection

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

# A private or missing repo must fail, not hang the clone waiting for a password.
os.environ["GIT_TERMINAL_PROMPT"] = "0"

_progress: dict[str, IndexProgress] = {}
_lock = threading.Lock()


def start_indexing(repo_url: str) -> str:
    """Clone (if needed) and index a repo in a background thread.
    Returns the repo_name immediately — the actual work continues
    after this returns; poll get_progress(repo_name) for live status."""
    repo_name = repo_name_from_url(repo_url)
    _index_in_background(repo_name, lambda: clone_repo(repo_url))
    return repo_name


def restore_indexed_repos() -> list[str]:
    """At startup, bring back every repo that is already cloned and has
    stored embeddings. The repo list lives in memory, so without this a
    restart forgets them all. Unchanged chunks come from the cache, so
    this makes no embedding calls unless the code changed."""
    restored = []
    if not TARGET_REPOS_DIR.is_dir():
        return restored
    for repo_path in sorted(TARGET_REPOS_DIR.iterdir()):
        if not (repo_path / ".git").exists():
            continue
        if get_collection(repo_path.name).count() == 0:
            continue  # cloned but never embedded: leave it for an explicit add
        _index_in_background(repo_path.name, lambda p=repo_path: p)
        restored.append(repo_path.name)
    return restored


def _index_in_background(repo_name: str, get_repo_path: Callable[[], Path]) -> None:
    with _lock:
        _progress[repo_name] = IndexProgress(
            repo_name=repo_name,
            status="cloning",
            files_total=0,
            files_done=0,
            chunks_embedded=0,
            chunks_cached=0,
        )

    def on_progress(p: IndexProgress) -> None:
        with _lock:
            _progress[repo_name] = p

    def run() -> None:
        try:
            repo_path = get_repo_path()
            build_repo_index(repo_path, repo_name, client, progress_cb=on_progress)
        except Exception as e:
            with _lock:
                prior = _progress.get(repo_name)
                _progress[repo_name] = IndexProgress(
                    repo_name=repo_name,
                    status="error",
                    files_total=prior.files_total if prior else 0,
                    files_done=prior.files_done if prior else 0,
                    chunks_embedded=prior.chunks_embedded if prior else 0,
                    chunks_cached=prior.chunks_cached if prior else 0,
                    error=str(e),
                    skipped=prior.skipped if prior else [],
                )

    threading.Thread(target=run, daemon=True).start()


def get_progress(repo_name: str) -> Optional[IndexProgress]:
    with _lock:
        return _progress.get(repo_name)


def list_known_repo_names() -> list[str]:
    with _lock:
        return list(_progress.keys())
