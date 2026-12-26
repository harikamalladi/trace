"""
The Gemini models Trace uses, defined once.

EMBED_MODEL must be the same everywhere: chunks are embedded with it at
indexing time and questions are embedded with it at search time. Vectors
from two different embedding models aren't comparable, so a mismatch would
quietly break semantic search. Changing it also means re-embedding every
repo (delete chroma_store/), since the stored vectors came from the old one.
"""

ANSWER_MODEL = "gemini-flash-lite-latest"  # answers, the agent loop, formatting
EMBED_MODEL = "gemini-embedding-001"  # chunks and questions
# Grades answers in eval/eval.py. A stronger model than the one being graded,
# so the system isn't marking its own homework with the same brain.
JUDGE_MODEL = "gemini-flash-latest"
