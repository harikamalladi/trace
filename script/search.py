"""
Phase 3, step 4: given a question, embed it and rank every chunk in a
file by how relevant it is, using cosine similarity over embeddings.
"""

import os

from dotenv import load_dotenv
from google import genai

from chunk_code import extract_chunks
from embed_chunks import embed_chunks
from retrieval import cosine_similarity

FILE_PATH = "target_repos/click/src/click/utils.py"
QUESTION = "How does this code decide whether to write output as text or as bytes?"
TOP_K = 5


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    with open(FILE_PATH, "r") as f:
        source = f.read()

    chunks = extract_chunks(source)
    embedded_chunks = embed_chunks(chunks, client)

    query_response = client.models.embed_content(
        model="gemini-embedding-001",
        contents=QUESTION,
    )
    query_vector = query_response.embeddings[0].values

    scored = [
        (cosine_similarity(query_vector, ec.embedding), ec.chunk)
        for ec in embedded_chunks
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    print(f"Question: {QUESTION}\n")
    print(f"Top {TOP_K} most relevant chunks:")
    for score, chunk in scored[:TOP_K]:
        print(f"  {score:.4f}  {chunk.type}: {chunk.name} (lines {chunk.lineno}-{chunk.end_lineno})")
