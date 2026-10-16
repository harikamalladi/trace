"""
Phase 14: smoke test for the unified answering engine. One easy question
expected to stay on the fast (retrieval-only) path, and one question
deliberately chosen to need escalation: our chunker (chunk_code.py) only
extracts functions/classes/methods, never bare import statements, so a
question about a file's imports has nothing useful in retrieved context
and should push the fast path to report insufficient and escalate.
"""

import os

from dotenv import load_dotenv
from google import genai

from answer_engine import answer_question
from paths import TARGET_REPOS_DIR
from repo_registry import build_repo_index

REPO_NAME = "click"


def print_step(step):
    print(f"    {step.tool_name}({step.args}) -> {step.result_summary[:120]}")


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    repo_path = TARGET_REPOS_DIR / REPO_NAME
    print(f"Indexing {REPO_NAME}...")
    repo_index = build_repo_index(repo_path, REPO_NAME, client)
    print(f"Indexed: {len(repo_index.chunks)} chunks across "
          f"{len({c.file for c in repo_index.chunks})} files\n")

    questions = [
        ("What does the echo function do?", "expected: fast path"),
        ("What modules does utils.py import that core.py does not?", "expected: escalation"),
    ]

    for question, expectation in questions:
        print(f"=== Question: {question} ({expectation}) ===")
        result = answer_question(
            client, repo_index, question, str(repo_path), on_step=print_step
        )
        print(f"  path taken: {result.path}")
        print(f"  answer: {result.answer}")
        print("  citations:")
        for c in result.citations:
            print(f"    {c.chunk_name} ({c.file}, lines {c.lineno}-{c.end_lineno})")
        print()
