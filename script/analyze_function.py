"""
Phase 1: feed one function's source to Gemini, get back structured JSON
describing its purpose, inputs, and side effects.
"""

import os

from google import genai
from google.genai import types
from dotenv import load_dotenv
from pydantic import BaseModel


class FunctionAnalysis(BaseModel):
    purpose: str
    inputs: list[str]
    side_effects: list[str]


# Real function from target_repos/click/src/click/utils.py, lines 252-347.
# Docstring/comments trimmed since we're asking the model to describe the
# function itself, not repeat its documentation.
FUNCTION_SOURCE = '''
def echo(
    message: object = None,
    file: t.IO[t.Any] | None = None,
    nl: bool = True,
    err: bool = False,
    color: bool | None = None,
) -> None:
    if file is None:
        if err:
            file = _default_text_stderr()
        else:
            file = _default_text_stdout()
        if file is None:
            return

    match message:
        case str() | bytes() | bytearray():
            out = message
        case None:
            out = ""
        case _:
            out = str(message)

    if nl:
        if isinstance(out, str):
            out += "\\n"
        else:
            out += b"\\n"

    if not out:
        file.flush()
        return

    if isinstance(out, (bytes, bytearray)):
        binary_file = _find_binary_writer(file)
        if binary_file is not None:
            file.flush()
            binary_file.write(out)
            binary_file.flush()
            return
    elif should_strip_ansi(file, resolve_color_default(color)):
        out = strip_ansi(out)

    file.write(out)
    file.flush()
'''

PROMPT = f"""Analyze the following Python function and describe:
- its overall purpose
- each input parameter, briefly
- any side effects (I/O, mutation, exceptions, etc.)

Function:
{FUNCTION_SOURCE}
"""

load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError("GEMINI_API_KEY not found — check your .env file")

client = genai.Client(api_key=api_key)

response = client.models.generate_content(
    model="gemini-flash-latest",
    contents=PROMPT,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=FunctionAnalysis,
    ),
)

print("Raw JSON from the model:")
print(response.text)

print("\nParsed into a FunctionAnalysis object:")
analysis = response.parsed
print("Purpose:", analysis.purpose)
print("Inputs:")
for item in analysis.inputs:
    print(" -", item)
print("Side effects:")
for item in analysis.side_effects:
    print(" -", item)
