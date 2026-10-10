"""
Phase 3, step 2: embed every chunk extracted from a file (Phase 2) and
pair each chunk with its embedding vector, ready to be searched later.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from google import genai

from chunk_code import Chunk, extract_chunks
from retry_utils import call_with_retry

FILE_PATH = "target_repos/click/src/click/utils.py"
MAX_BATCH_SIZE = 100  # Gemini's embed_content limit per request


@dataclass
class EmbeddedChunk:
    chunk: Chunk
    embedding: list[float]


def embed_chunks(chunks: list[Chunk], client: genai.Client) -> list[EmbeddedChunk]:
    embedded_chunks = []

    for i in range(0, len(chunks), MAX_BATCH_SIZE):
        batch = chunks[i : i + MAX_BATCH_SIZE]
        texts = [chunk.source for chunk in batch]

        response = call_with_retry(
            lambda: client.models.embed_content(
                model="gemini-embedding-001",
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
