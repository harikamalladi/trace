"""
Phase 5, steps 2-3: give the model the tool functions directly and let
it decide whether to call one. google-genai auto-generates each tool's
schema from its type hints + docstring, and (by default) automatically
executes the Python function itself when the model requests a call,
feeding the result back before producing a final answer.
"""

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import find_references, read_file, set_sandbox_root

QUESTION = "What functions elsewhere in the codebase call make_str, and what are they using it for?"


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    set_sandbox_root("target_repos/click")

    response = client.models.generate_content(
        model="gemini-3.6-flash",
        contents=QUESTION,
        config=types.GenerateContentConfig(
            tools=[read_file, find_references],
        ),
    )

    print(f"Question: {QUESTION}\n")
    print(f"Answer: {response.text}\n")

    print("Tool calls made:")
    for call in response.automatic_function_calling_history or []:
        for part in call.parts or []:
            if part.function_call:
                print(f"  {part.function_call.name}({dict(part.function_call.args)})")
