"""
Phase 3, step 1: embed a single piece of text and inspect what comes back.
Just proving the embedding API call works before building anything on it.
"""

import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

text = "Wraps a function so that it swallows exceptions."

response = client.models.embed_content(
    model="gemini-embedding-001",
    contents=text,
)

embedding = response.embeddings[0].values

print(f"Number of values in the vector: {len(embedding)}")
print(f"First 5 values: {embedding[:5]}")
