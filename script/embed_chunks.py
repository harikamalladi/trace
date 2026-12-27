"""
Phase 3, step 2: embed every chunk extracted from a file (Phase 2) and
pair each chunk with its embedding vector, ready to be searched later.
"""

import os
import time
from collections import deque
from dataclasses import dataclass

from dotenv import load_dotenv
from google import genai

from config import EMBED_MODEL
from chunk_code import Chunk, embedding_text, extract_chunks
from retry_utils import call_with_retry

FILE_PATH = "target_repos/click/src/click/utils.py"
MAX_BATCH_ITEMS = 100  # Gemini's documented hard limit on items per request
MAX_BATCH_CHARS = 25_000  # 3 batches fit in one minute of the pacing budget below
# found by testing: a 100-item/145K-char batch of real click code 429'd
# immediately (even with no other recent calls), but a 20-item/47K-char
# batch succeeded — so batching has to respect total text size, not just
# item count, or a handful of large functions can blow the limit well
# under 100 items. (That "undocumented limit" turned out to be the free
# tier's 30,000 embedding-tokens-per-minute quota: see the pacing below.)

# gemini-embedding-001 reads at most 2,048 tokens of each text (~8,000
# characters of code) and silently cuts the rest. So sending more is pure
# wasted quota: the vector comes out the same. Only the text we SEND for
# embedding is cut; the chunk itself keeps its full source for answers and
# BM25. Without this, FastAPI's `FastAPI` class chunk (~197K chars, ~49K
# tokens) could never be embedded at all on the free tier.
MAX_EMBED_CHARS = 8_000

# Pacing: the free tier allows 30,000 embedding tokens per minute. Code is
# roughly 3-4 chars per token, so 75,000 chars a minute stays safely under.
# 75,000 still drew repeated 429s on the full re-embed of FastAPI: dense
# code and the file/name headers run closer to 2.5 chars per token.
CHARS_PER_MINUTE = 50_000
_recent_sends: deque[tuple[float, int]] = deque()  # (time sent, chars sent)


def _wait_for_budget(chars: int) -> None:
    """Sleep until sending `chars` more would keep us under
    CHARS_PER_MINUTE over the last 60 seconds. Shared across every call in
    this process, so indexing file after file is paced as one stream."""
    while True:
        now = time.monotonic()
        while _recent_sends and now - _recent_sends[0][0] >= 60:
            _recent_sends.popleft()
        used = sum(c for _, c in _recent_sends)
        if not _recent_sends or used + chars <= CHARS_PER_MINUTE:
            return
        wait = 60 - (now - _recent_sends[0][0]) + 0.5
        print(f"  (pacing embeddings: {used:,} chars sent in the last minute, waiting {wait:.0f}s)")
        time.sleep(wait)


def _embed_text(chunk: Chunk) -> str:
    return embedding_text(chunk)[:MAX_EMBED_CHARS]


def _batches(chunks: list[Chunk], max_items: int, max_chars: int):
    batch: list[Chunk] = []
    batch_chars = 0

    for chunk in chunks:
        chunk_len = len(_embed_text(chunk))
        if batch and (len(batch) >= max_items or batch_chars + chunk_len > max_chars):
            yield batch
            batch = []
            batch_chars = 0

        batch.append(chunk)
        batch_chars += chunk_len

    if batch:
        yield batch


@dataclass
class EmbeddedChunk:
    chunk: Chunk
    embedding: list[float]


def embed_chunks(chunks: list[Chunk], client: genai.Client) -> list[EmbeddedChunk]:
    embedded_chunks = []

    for batch in _batches(chunks, MAX_BATCH_ITEMS, MAX_BATCH_CHARS):
        texts = [_embed_text(chunk) for chunk in batch]
        batch_chars = sum(len(t) for t in texts)

        _wait_for_budget(batch_chars)
        _recent_sends.append((time.monotonic(), batch_chars))
        response = call_with_retry(
            lambda: client.models.embed_content(
                model=EMBED_MODEL,
                contents=texts,
            )
        )

        embedded_chunks.extend(
            EmbeddedChunk(chunk=chunk, embedding=embedding.values)
            for chunk, embedding in zip(batch, response.embeddings)
        )

    return embedded_chunks


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    with open(FILE_PATH, "r") as f:
        source = f.read()

    chunks = extract_chunks(source)
    embedded_chunks = embed_chunks(chunks, client)

    print(f"Embedded {len(embedded_chunks)} chunks from {FILE_PATH}")
    for ec in embedded_chunks[:3]:
        print(f"  {ec.chunk.type}: {ec.chunk.name} -> vector of length {len(ec.embedding)}")
