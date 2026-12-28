"""
Phase 15: the FastAPI web server tying the whole engine together —
add a repo (clone + bounded index, backgrounded so the request returns
immediately), poll its indexing progress, list what's been added, ask
it a question, and fetch a file's raw content for the frontend's code
panel. Streaming the escalation path's live steps is Phase 18 — every
endpoint here is a plain synchronous JSON response.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import subprocess

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend import state
from backend.schemas import (
    AddRepoRequest,
    AddRepoResponse,
    AskRequest,
    FileContentResponse,
    RepoFilesResponse,
    RepoStatusResponse,
)
from script.answer_engine import EngineAnswer, answer_question
from script.repo_registry import get_repo_index
from script.tools import read_source

app = FastAPI(title="Trace API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _status_response(progress) -> RepoStatusResponse:
    return RepoStatusResponse(
        repo_name=progress.repo_name,
        status=progress.status,
        files_total=progress.files_total,
        files_done=progress.files_done,
        chunks_embedded=progress.chunks_embedded,
        chunks_cached=progress.chunks_cached,
        current_file=progress.current_file,
        error=progress.error,
        skipped=progress.skipped,
    )


@app.post("/repos", response_model=AddRepoResponse, status_code=202)
def add_repo(body: AddRepoRequest) -> AddRepoResponse:
    repo_name = state.start_indexing(body.repo_url)
    return AddRepoResponse(repo_name=repo_name, status="cloning")


@app.get("/repos/{repo_name}/status", response_model=RepoStatusResponse)
def repo_status(repo_name: str) -> RepoStatusResponse:
    progress = state.get_progress(repo_name)
    if progress is None:
        raise HTTPException(status_code=404, detail=f"No repo named '{repo_name}' is known")
    return _status_response(progress)


@app.get("/repos", response_model=list[RepoStatusResponse])
def list_repos() -> list[RepoStatusResponse]:
    results = []
    for name in state.list_known_repo_names():
        progress = state.get_progress(name)
        if progress:
            results.append(_status_response(progress))
    return results


@app.post("/repos/{repo_name}/ask", response_model=EngineAnswer)
def ask(repo_name: str, body: AskRequest) -> EngineAnswer:
    repo_index = get_repo_index(repo_name)
    if repo_index is None:
        raise HTTPException(status_code=404, detail=f"Repo '{repo_name}' is not indexed yet")

    return answer_question(state.client, repo_index, body.question, str(repo_index.repo_path))


@app.get("/repos/{repo_name}/file", response_model=FileContentResponse)
def get_file(repo_name: str, path: str = Query(...)) -> FileContentResponse:
    repo_index = get_repo_index(repo_name)
    if repo_index is None:
        raise HTTPException(status_code=404, detail=f"Repo '{repo_name}' is not indexed yet")

    # Plain text for the code panel: the UI draws its own line numbers.
    # (The model's read_file tool prefixes numbers, so it can't be used here.)
    try:
        content = read_source(path, repo_index.repo_path)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e))

    return FileContentResponse(path=path, content=content, total_lines=content.count("\n") + 1)


# Binary files can't be shown in the code panel, so the file browser leaves them out.
BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".webp", ".pdf", ".zip", ".gz",
    ".tar", ".whl", ".woff", ".woff2", ".ttf", ".otf", ".pyc", ".so", ".dylib", ".bin",
}


@app.get("/repos/{repo_name}/files", response_model=RepoFilesResponse)
def list_files(repo_name: str) -> RepoFilesResponse:
    """Every text file git tracks in the repo, for the file browser.
    `git ls-files` skips .git/, build output and anything .gitignore'd."""
    repo_index = get_repo_index(repo_name)
    if repo_index is None:
        raise HTTPException(status_code=404, detail=f"Repo '{repo_name}' is not indexed yet")

    result = subprocess.run(
        ["git", "ls-files"], cwd=repo_index.repo_path, capture_output=True, text=True
    )
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=f"git ls-files failed: {result.stderr.strip()}")

    files = [
        f for f in result.stdout.splitlines()
        if Path(f).suffix.lower() not in BINARY_EXTENSIONS
    ]
    return RepoFilesResponse(files=sorted(files))
