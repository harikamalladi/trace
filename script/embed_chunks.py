"""
Phase 3, step 2: embed every chunk extracted from a file (Phase 2) and
pair each chunk with its embedding vector, ready to be searched later.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from google import genai

from config import EMBED_MODEL
from chunk_code import Chunk, extract_chunks
from retry_utils import call_with_retry

FILE_PATH = "target_repos/click/src/click/utils.py"
MAX_BATCH_ITEMS = 100  # Gemini's documented hard limit on items per request
MAX_BATCH_CHARS = 40_000  # a separate, undocumented per-call text-volume limit
# found by testing: a 100-item/145K-char batch of real click code 429'd
# immediately (even with no other recent calls), but a 20-item/47K-char
# batch succeeded — so batching has to respect total text size, not just
# item count, or a handful of large functions can blow the limit well
# under 100 items.


def _batches(chunks: list[Chunk], max_items: int, max_chars: int):
    batch: list[Chunk] = []
    batch_chars = 0

    for chunk in chunks:
        chunk_len = len(chunk.source)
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
        texts = [chunk.source for chunk in batch]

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
