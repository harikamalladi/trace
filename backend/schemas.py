"""
Phase 15: request/response models for the HTTP boundary. EngineAnswer
(script.answer_engine) and CaseStep (script.agent_loop) are already
Pydantic models and get reused directly as response shapes elsewhere —
these are just the request bodies and the few response shapes that
don't already exist inside the engine itself.
"""

from typing import Optional

from pydantic import BaseModel, Field


class AddRepoRequest(BaseModel):
    repo_url: str


class AddRepoResponse(BaseModel):
    repo_name: str
    status: str


class AskRequest(BaseModel):
    # long enough for any real question, short enough that nobody pastes a whole file
    question: str = Field(min_length=1, max_length=1000)


class SkippedFile(BaseModel):
    file: str
    reason: str


class RepoStatusResponse(BaseModel):
    repo_name: str
    status: str
    files_total: int
    files_done: int
    chunks_embedded: int
    chunks_cached: int
    current_file: Optional[str] = None
    error: Optional[str] = None
    skipped: list[SkippedFile] = []


class FileContentResponse(BaseModel):
    path: str
    content: str
    total_lines: int


class RepoFilesResponse(BaseModel):
    files: list[str]  # repo-relative paths, sorted
