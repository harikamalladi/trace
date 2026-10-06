"""
Phase 11: a single entry point that ties everything together for ANY
GitHub repo — clone on demand, index, retrieve (hybrid), answer with
citations. This is what a frontend would eventually call into.
"""

import argparse
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

from chunk_code import extract_chunks
from hybrid_retrieval import bm25_ranked_ids, build_bm25_index, hybrid_search
from qa import GroundedAnswer, build_context_block, build_prompt
from repo_manager import clone_repo, repo_name_from_url
from retry_utils import call_with_retry
from tools import set_sandbox_root
from vector_store import get_collection, index_chunks, query

TOP_K = 5
CANDIDATE_POOL = 20


def ask(repo_url: str, file_path: str, question: str) -> None:
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    repo_local_path = clone_repo(repo_url)
    repo_name = repo_name_from_url(repo_url)
    set_sandbox_root(str(repo_local_path))

    full_path = repo_local_path / file_path
    with open(full_path) as f:
        source = f.read()

    chunks = extract_chunks(source)
    collection = get_collection(repo_name)
    embedded, cached = index_chunks(collection, chunks, client, str(full_path))
    print(f"Indexed {full_path}: {embedded} newly embedded, {cached} loaded from cache\n")

    q_resp = client.models.embed_content(model="gemini-embedding-001", contents=question)
    q_vec = q_resp.embeddings[0].values

    matches = query(collection, q_vec, top_k=CANDIDATE_POOL, file_path=str(full_path))
    semantic_ids = [m["id"] for m in matches]

    bm25_index = build_bm25_index(chunks)
    bm25_ids = bm25_ranked_ids(bm25_index, chunks, question, top_k=CANDIDATE_POOL)

    scored = hybrid_search(semantic_ids, bm25_ids, chunks, top_k=TOP_K)
    context_block = build_context_block(scored, TOP_K, str(full_path))
    prompt = build_prompt(question, context_block)

    response = call_with_retry(
        lambda: client.models.generate_content(
            model="gemini-flash-lite-latest",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GroundedAnswer,
            ),
        )
    )

    result = response.parsed
    print(f"Question: {question}\n")
    print(f"Answer: {result.answer}\n")
    print("Citations:")
    for c in result.citations:
        print(f"  {c.chunk_name} (lines {c.lineno}-{c.end_lineno})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask Trace a question about any GitHub repo.")
    parser.add_argument("--repo", required=True, help="GitHub repo URL")
    parser.add_argument("--file", required=True, help="Path within the repo")
    parser.add_argument("--question", required=True)
    args = parser.parse_args()

    ask(args.repo, args.file, args.question)
