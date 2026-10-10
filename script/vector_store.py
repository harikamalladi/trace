"""
Phase 7: persistent vector store using ChromaDB. Chroma handles storage
and similarity search; we still compute embeddings ourselves via Gemini
(Phase 3's embed_chunks) and only call the API for chunks Chroma doesn't
already have, keyed by a content hash of the chunk's source.
"""

import hashlib

import chromadb

from chunk_code import Chunk
from embed_chunks import embed_chunks
from paths import CHROMA_DIR

DB_DIR = str(CHROMA_DIR)


def get_collection(repo_name: str):
    """One Chroma collection per repo — stronger isolation than filtering
    a shared collection by metadata (Phase 9's file_path filter): two
    repos' chunks are never even stored in the same place, so cross-repo
    leakage isn't possible by construction."""
    client = chromadb.PersistentClient(path=DB_DIR)
    return client.get_or_create_collection(
        name=f"code_chunks_{repo_name}",
        metadata={"hnsw:space": "cosine"},
    )


def delete_collection(repo_name: str) -> None:
    """Delete one repo's collection, leaving every other repo's cached
    embeddings untouched."""
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        client.delete_collection(name=f"code_chunks_{repo_name}")
    except chromadb.errors.NotFoundError:
        pass  # already doesn't exist


def chunk_id(chunk: Chunk) -> str:
    """Content hash of the chunk's source — stable as long as the code
    doesn't change, so re-running on unchanged code always maps to the
    same id and never needs re-embedding."""
    return hashlib.sha256(chunk.source.encode()).hexdigest()


def index_chunks(collection, chunks: list[Chunk], genai_client, file_path: str) -> tuple[int, int]:
    """Embed and store only chunks not already in the collection.
    Returns (embedded_count, cached_count)."""
    if not chunks:
        return 0, 0

    ids = [chunk_id(c) for c in chunks]
    existing_ids = set(collection.get(ids=ids)["ids"])

    missing = [(id_, c) for id_, c in zip(ids, chunks) if id_ not in existing_ids]

    if missing:
        missing_chunks = [c for _, c in missing]
        embedded = embed_chunks(missing_chunks, genai_client)

        collection.upsert(
            ids=[id_ for id_, _ in missing],
            embeddings=[ec.embedding for ec in embedded],
            documents=[ec.chunk.source for ec in embedded],
            metadatas=[
                {
                    "name": ec.chunk.name,
                    "type": ec.chunk.type,
                    "lineno": ec.chunk.lineno,
                    "end_lineno": ec.chunk.end_lineno,
                    "file": file_path,
                }
                for ec in embedded
            ],
        )

    return len(missing), len(chunks) - len(missing)


def query(
    collection,
    query_embedding: list[float],
    top_k: int = 5,
    file_path: str | None = None,
) -> list[dict]:
    """Semantic search over the collection. Pass file_path to scope
    results to one file — without it, the query runs over every file
    ever indexed into this collection, which can leak unrelated chunks
    from other files into the results."""
    where = {"file": file_path} if file_path else None
    results = collection.query(query_embeddings=[query_embedding], n_results=top_k, where=where)

    matches = []
    for i in range(len(results["ids"][0])):
        distance = results["distances"][0][i]
        matches.append(
            {
                "id": results["ids"][0][i],
                "similarity": 1 - distance,  # cosine distance -> similarity
                "metadata": results["metadatas"][0][i],
                "source": results["documents"][0][i],
            }
        )
    return matches
