"""
Phase 9: hybrid retrieval. Combines Phase 7's semantic (embedding) search
with classic BM25 keyword search, merged via Reciprocal Rank Fusion
(RRF), so an exact-term match isn't lost to pure semantic similarity,
and a paraphrased question isn't lost to pure keyword matching.
"""

import re

from rank_bm25 import BM25Okapi

from chunk_code import Chunk
from vector_store import chunk_id

# Common English words that carry no real search signal but are still
# frequent enough to create noise matches — found this the hard way:
# across a whole repo, BM25's length normalization gave short, unrelated
# functions a higher score than a long, genuinely correct one (click's
# own echo()), purely because both happened to contain words like "the"
# or "do" and short documents get a disproportionate boost for any
# match. Filtering these out applies to both the corpus and the query,
# since BM25 needs the same vocabulary treatment on both sides.
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "do", "does", "did", "doing", "what", "how", "why", "when", "where",
    "who", "which", "this", "that", "these", "those", "it", "its", "of",
    "in", "on", "at", "to", "for", "with", "and", "or", "but", "not",
    "have", "has", "had", "will", "would", "should", "can", "could", "so",
}


def tokenize(text: str) -> list[str]:
    """Lowercase + split on non-word characters, dropping stopwords.
    \\w includes underscore, so snake_case identifiers like
    find_references stay as one token — matches our chunks' naming
    style and preserves exact symbol matches."""
    words = re.findall(r"\w+", text.lower())
    return [w for w in words if w not in STOPWORDS]


def build_bm25_index(chunks: list[Chunk]) -> BM25Okapi:
    tokenized_corpus = [tokenize(c.source) for c in chunks]
    return BM25Okapi(tokenized_corpus)


def bm25_ranked_ids(bm25: BM25Okapi, chunks: list[Chunk], question: str, top_k: int) -> list[str]:
    scores = bm25.get_scores(tokenize(question))
    ranked = sorted(zip(chunks, scores), key=lambda pair: pair[1], reverse=True)
    return [chunk_id(c) for c, _ in ranked[:top_k]]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    """Each ranking is a list of ids, best first. RRF rewards an id for
    showing up near the top of ANY ranking, without needing the two
    methods' raw scores (cosine similarity vs. BM25 score) to be on
    comparable scales — only each method's own rank order matters."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1 / (k + rank)
    return scores


def hybrid_search(
    semantic_ids: list[str],
    bm25_ids: list[str],
    chunks: list[Chunk],
    top_k: int,
) -> list[tuple[float, Chunk]]:
    fused = reciprocal_rank_fusion([semantic_ids, bm25_ids])
    ranked_ids = sorted(fused, key=lambda id_: fused[id_], reverse=True)

    by_id = {chunk_id(c): c for c in chunks}
    results = [(fused[id_], by_id[id_]) for id_ in ranked_ids if id_ in by_id]
    return results[:top_k]
