"""
Quick sanity check: confirms the venv, installed packages, and API key
are all working before we write any real Trace logic.
"""

import os
from google import genai
from dotenv import load_dotenv

load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError("GEMINI_API_KEY not found — check your .env file")

client = genai.Client(api_key=api_key)

response = client.models.generate_content(
    model="gemini-flash-latest",
    contents="Say hello in exactly 3 words.",
)

print("It works! Model replied:")
print(response.text)

