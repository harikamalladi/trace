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
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from google import genai

from script.indexer import IndexProgress
from script.repo_manager import clone_repo, repo_name_from_url
from script.repo_registry import build_repo_index

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

_progress: dict[str, IndexProgress] = {}
_lock = threading.Lock()


def start_indexing(repo_url: str) -> str:
    """Clone (if needed) and index a repo in a background thread.
    Returns the repo_name immediately — the actual work continues
    after this returns; poll get_progress(repo_name) for live status."""
    repo_name = repo_name_from_url(repo_url)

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
            repo_path = clone_repo(repo_url)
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
    return repo_name


def get_progress(repo_name: str) -> Optional[IndexProgress]:
    with _lock:
        return _progress.get(repo_name)


def list_known_repo_names() -> list[str]:
    with _lock:
        return list(_progress.keys())
