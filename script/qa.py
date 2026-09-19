"""
Phase 4: grounded Q&A. Combine Phase 3's retrieval with the model,
requiring it to answer using only the retrieved chunks and to cite
file/function/line for every claim.
"""

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from chunk_code import Chunk, extract_chunks
from embed_chunks import embed_chunks
from retrieval import cosine_similarity

FILE_PATH = "target_repos/click/src/click/utils.py"
TOP_K = 5


class Citation(BaseModel):
    chunk_name: str = Field(
        description="The exact function or method name only — e.g. 'echo' or "
        "'ClassName.method_name'. No file paths, no line numbers, no extra text."
    )
    lineno: int = Field(
        description="Start line of the SMALLEST line range that directly supports "
        "this one specific claim — not the whole function's range."
    )
    end_lineno: int = Field(
        description="End line of the smallest supporting range for this one claim."
    )


class GroundedAnswer(BaseModel):
    answer: str
    citations: list[Citation] = Field(
        description="One citation per distinct claim made in the answer. If the "
        "answer makes three separate claims, include three citations, each scoped "
        "to only the lines that support that specific claim."
    )


def build_context_block(scored_chunks: list[tuple[float, Chunk]], top_k: int) -> str:
    blocks = []
    for score, chunk in scored_chunks[:top_k]:
        blocks.append(
            f"### {chunk.name} ({chunk.type}) — {FILE_PATH}, lines {chunk.lineno}-{chunk.end_lineno}\n"
            f"```python\n{chunk.source}\n```"
        )
    return "\n\n".join(blocks)


def build_prompt(question: str, context_block: str) -> str:
    return f"""You are analyzing a codebase. Answer the question using ONLY the code chunks below.

For every distinct claim you make, cite it separately:
- chunk_name must be exactly the function/method name shown in the "###" heading below — nothing else appended.
- The line range must be the smallest span of lines that actually supports that one claim, not the entire function.
- The range must include the line where the described action actually executes (e.g. the write/return/assignment itself), not just the condition or comment that leads up to it.
- If two claims are supported by different lines, give two separate citations, even if they're in the same function.

If the provided chunks don't contain enough information to answer, say so directly — do not guess.

Code chunks:
{context_block}

Question: {question}
"""


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    with open(FILE_PATH, "r") as f:
        source = f.read()

    chunks = extract_chunks(source)
    embedded_chunks = embed_chunks(chunks, client)

    question = "How does this code decide whether to write output as text or as bytes?"
    query_response = client.models.embed_content(
        model="gemini-embedding-001",
        contents=question,
    )
    query_vector = query_response.embeddings[0].values

    scored = [
        (cosine_similarity(query_vector, ec.embedding), ec.chunk)
        for ec in embedded_chunks
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    context_block = build_context_block(scored, TOP_K)
    prompt = build_prompt(question, context_block)

    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=GroundedAnswer,
        ),
    )

    result = response.parsed

    print(f"Question: {question}\n")
    print(f"Answer: {result.answer}\n")
    print("Citations:")
    for c in result.citations:
        print(f"  {c.chunk_name} (lines {c.lineno}-{c.end_lineno})")
