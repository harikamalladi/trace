"""
Phase 7: persistent vector store using ChromaDB. Chroma handles storage
and similarity search; we still compute embeddings ourselves via Gemini
(Phase 3's embed_chunks) and only call the API for chunks Chroma doesn't
already have, keyed by a content hash of the chunk's source.
"""

import hashlib

import chromadb

from chunk_code import Chunk, embedding_text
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
    """Hash of exactly the text that gets embedded (file + name header +
    source). Stable while the code doesn't change, so unchanged chunks are
    never re-embedded; and if the embedded text changes in any way, the id
    changes too, so a stale vector can never be reused by mistake."""
    return hashlib.sha256(embedding_text(chunk).encode()).hexdigest()


def prune_stale(collection, chunks: list[Chunk]) -> int:
    """Delete stored embeddings whose chunk no longer exists (the code
    changed, the chunker changed, or the file is no longer indexed).
    Left in place they would still be returned by semantic search and
    take slots in the candidate pool. Returns how many were deleted."""
    keep = {chunk_id(c) for c in chunks}
    stale = [id_ for id_ in collection.get(include=[])["ids"] if id_ not in keep]
    if stale:
        collection.delete(ids=stale)
    return len(stale)


def index_chunks(collection, chunks: list[Chunk], genai_client, file_path: str) -> tuple[int, int]:
    """Embed and store only chunks not already in the collection.
    Returns (embedded_count, cached_count).

    The id hashes file + name + source, so identical one-line stubs in
    different classes (common in click) now get separate ids. Two chunks
    can still share an id if a file defines the same name twice with the
    same code; we dedupe by id here (keeping the first) so indexing
    doesn't crash on duplicate ids."""
    if not chunks:
        return 0, 0

    first_by_id: dict[str, Chunk] = {}
    for c in chunks:
        cid = chunk_id(c)
        first_by_id.setdefault(cid, c)

    ids = list(first_by_id.keys())
    existing_ids = set(collection.get(ids=ids)["ids"])

    missing = [(id_, c) for id_, c in first_by_id.items() if id_ not in existing_ids]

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

    return len(missing), len(first_by_id) - len(missing)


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
