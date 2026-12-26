"""
Index one repo end to end with real Gemini calls, then ask it one question.
A quick end-to-end check after changing the indexer.

Usage: .venv/bin/python script/smoke_index.py <repo_name> "<question>"
"""

import os
import sys
import time

from dotenv import load_dotenv
from google import genai

from answer_engine import answer_question
from paths import PROJECT_ROOT, TARGET_REPOS_DIR
from repo_registry import build_repo_index

repo_name, question = sys.argv[1], sys.argv[2]

load_dotenv(PROJECT_ROOT / ".env")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

start = time.time()
idx = build_repo_index(TARGET_REPOS_DIR / repo_name, repo_name, client)
p = idx.progress
print(
    f"INDEXED {repo_name} in {time.time() - start:.0f}s: files={p.files_total}, chunks={len(idx.chunks)}, "
    f"newly embedded={p.chunks_embedded}, from cache={p.chunks_cached}, skipped files={len(p.skipped)}"
)
print("async chunks:", sum(1 for c in idx.chunks if c.source.lstrip().startswith("async def")))

start = time.time()
answer = answer_question(client, idx, question, str(idx.repo_path))
print(f"\nQ: {question}\npath={answer.path}, {time.time() - start:.0f}s\nA: {answer.answer}\nCitations:")
for c in answer.citations:
    print(f"  {c.chunk_name}  {c.file.split('target_repos/', 1)[-1]}:{c.lineno}-{c.end_lineno}")
