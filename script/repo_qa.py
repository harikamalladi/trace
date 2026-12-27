"""
Phase 14: repo-wide version of qa.py's fast path. Same hybrid-retrieval
+ structured-citation approach, but searches across every file indexed
for a repo (Phase 13) instead of one file the caller already names, and
asks the model to self-report whether it actually had enough to answer
confidently — the signal answer_engine.py uses to decide whether to
escalate to the tool-digging agent.
"""

from google.genai import types
from pydantic import BaseModel, Field

from config import ANSWER_MODEL, EMBED_MODEL
from chunk_code import Chunk
from hybrid_retrieval import bm25_ranked_ids, hybrid_search
from qa import Citation
from retry_utils import call_with_retry
from vector_store import query

CANDIDATE_POOL = 20
TOP_K = 5


class FastPathAnswer(BaseModel):
    answer: str
    citations: list[Citation] = Field(
        description="One citation per distinct claim, each with the exact "
        "chunk name and the smallest supporting line range."
    )
    needs_every_usage: bool = Field(
        description="True if the question asks for every place something is "
        "used, called or referenced (e.g. 'which functions call X', 'where is "
        "X used'). The chunks above are only the few closest matches to the "
        "question, so they can never show that such a list is complete."
    )
    sufficient: bool = Field(
        description="True only if the code chunks above actually gave you "
        "enough to answer confidently. False if you had to guess, if the "
        "chunks don't cover what's being asked, or if answering well would "
        "need other files not shown here. When unsure, prefer False — a "
        "cautious False just means someone looks a bit harder, but a wrong "
        "True means a confident, unverified answer gets trusted."
    )


def numbered(chunk: Chunk) -> str:
    """The chunk's source with its real file line number on every line.
    Without them the model counted lines from the chunk's start and its
    citations were often a few lines off (the eval caught 135 for 138)."""
    return "\n".join(
        f"{chunk.lineno + i:>5}| {line}" for i, line in enumerate(chunk.source.splitlines())
    )


def build_context_block_multi(scored: list[tuple[float, Chunk]], top_k: int) -> str:
    blocks = []
    for score, chunk in scored[:top_k]:
        blocks.append(
            f"### {chunk.name} ({chunk.type}) — {chunk.file}, lines {chunk.lineno}-{chunk.end_lineno}\n"
            f"```python\n{numbered(chunk)}\n```"
        )
    return "\n\n".join(blocks)


def build_prompt_multi(question: str, context_block: str) -> str:
    return f"""You are analyzing a codebase. Answer the question using ONLY the code chunks below, which may come from several different files.

For every distinct claim you make, cite it separately:
- chunk_name must be exactly the function/method name shown in the "###" heading below — nothing else appended.
- file must be the exact file path shown in that same "###" heading, copied verbatim — this matters especially here since chunks come from different files.
- The line range must be the smallest span of lines that actually supports that one claim, not the entire function.
- The range must include the line where the described action actually executes, not just the condition or comment leading up to it.
- Every code line starts with its real line number ("  342| ..."). Copy line numbers from there; never count lines yourself.
- If two claims are supported by different lines (even across different files), give two separate citations.

Report whether the question asks for every usage or caller of something (see `needs_every_usage`).

Also report whether these chunks actually gave you enough to answer confidently — see the `sufficient` field. If they don't, still give your best partial answer, but set sufficient to false rather than guessing with confidence.

Code chunks:
{context_block}

Question: {question}
"""


def fast_path(client, repo_index, question: str) -> FastPathAnswer:
    q_resp = call_with_retry(
        lambda: client.models.embed_content(model=EMBED_MODEL, contents=question)
    )
    q_vec = q_resp.embeddings[0].values

    matches = query(repo_index.collection, q_vec, top_k=CANDIDATE_POOL)
    semantic_ids = [m["id"] for m in matches]

    bm25_ids = bm25_ranked_ids(repo_index.bm25_index, repo_index.chunks, question, top_k=CANDIDATE_POOL)

    scored = hybrid_search(semantic_ids, bm25_ids, repo_index.chunks, top_k=TOP_K)
    context_block = build_context_block_multi(scored, TOP_K)
    prompt = build_prompt_multi(question, context_block)

    response = call_with_retry(
        lambda: client.models.generate_content(
            model=ANSWER_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=FastPathAnswer,
            ),
        )
    )
    return response.parsed
