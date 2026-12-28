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

import os
import re
import subprocess
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from backend import state
from backend.rate_limit import new_repos_limiter, questions_limiter
from backend.schemas import (
    AddRepoRequest,
    AddRepoResponse,
    AskRequest,
    FileContentResponse,
    RepoFilesResponse,
    RepoStatusResponse,
)
from script.answer_engine import EngineAnswer, answer_question
from script.repo_manager import repo_name_from_url
from script.repo_registry import get_repo_index
from script.tools import read_source

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # The repo list lives in memory: bring back everything already indexed on disk.
    restored = state.restore_indexed_repos()
    print(f"Restoring {len(restored)} indexed repos: {', '.join(restored) or 'none'}")
    yield


app = FastAPI(title="Trace API", lifespan=lifespan)

# Public GitHub repos only: https://github.com/<owner>/<repo>, optionally ending in .git or /
GITHUB_URL = re.compile(r"^https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+?(\.git)?/?$")

# Which websites may call this API from a browser. Locally that's the Vite
# dev server; when deployed, ALLOWED_ORIGINS holds the live site's address
# (comma-separated if several), e.g. https://trace.vercel.app
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in ALLOWED_ORIGINS if o.strip()],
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
def add_repo(body: AddRepoRequest, request: Request) -> AddRepoResponse:
    url = body.repo_url.strip()
    if not GITHUB_URL.match(url):
        raise HTTPException(
            status_code=400,
            detail="Paste a public GitHub repo link, like https://github.com/pallets/click",
        )
    try:
        name = repo_name_from_url(url)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    # Re-opening a repo that's already here costs nothing, so only new ones count.
    if state.get_progress(name) is None:
        new_repos_limiter.check(request)
    repo_name = state.start_indexing(url)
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
def ask(repo_name: str, body: AskRequest, request: Request) -> EngineAnswer:
    repo_index = get_repo_index(repo_name)
    if repo_index is None:
        raise HTTPException(status_code=404, detail=f"Repo '{repo_name}' is not indexed yet")
    questions_limiter.check(request)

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
