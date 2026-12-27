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
    find_references stay as one token, which keeps exact symbol matches.
    Each identifier ALSO adds its parts: `__add__` -> add, `check_api_key`
    -> check, api, key, `HTTPBasic` -> http, basic. Without the parts, a
    question in plain words ("add a string to Markup") can never match the
    method that does it (`__add__`)."""
    tokens = []
    for word in re.findall(r"\w+", text):
        parts = [p.lower() for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", word)]
        whole = word.lower()
        tokens.append(whole)
        if len(parts) > 1 or (parts and parts[0] != whole):
            tokens.extend(parts)
    return [t for t in tokens if t not in STOPWORDS]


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


# How many of each method's own top picks are guaranteed a place in the
# final results before RRF fills the rest. Plain RRF favours chunks both
# methods rank "fairly well" over a chunk one method ranks first: 1/61 for
# #1 in one list loses to 1/68 + 1/68 for #8 in both. In the eval that let
# FastAPI's 400-line, documentation-heavy get()/post() methods push out
# serialize_response, which semantic search had at #1.
PROTECTED_PER_METHOD = 2


def hybrid_search(
    semantic_ids: list[str],
    bm25_ids: list[str],
    chunks: list[Chunk],
    top_k: int,
    protected: int = PROTECTED_PER_METHOD,
) -> list[tuple[float, Chunk]]:
    fused = reciprocal_rank_fusion([semantic_ids, bm25_ids])
    by_id = {chunk_id(c): c for c in chunks}

    picked: list[str] = []
    # Take the protected picks alternately (semantic #1, bm25 #1, semantic
    # #2, ...) so neither method can use up all the protected slots.
    for rank in range(protected):
        for ranking in (semantic_ids, bm25_ids):
            known = [i for i in ranking if i in by_id]
            if rank < len(known) and known[rank] not in picked:
                picked.append(known[rank])

    for id_ in sorted(fused, key=lambda i: fused[i], reverse=True):
        if id_ in by_id and id_ not in picked:
            picked.append(id_)

    # Final order: by RRF score, so the strongest overall chunk still comes first.
    picked = sorted(picked[:top_k], key=lambda i: fused[i], reverse=True)
    return [(fused[i], by_id[i]) for i in picked]
