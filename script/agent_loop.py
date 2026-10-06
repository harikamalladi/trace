"""
Phase 10: a manual ReAct-style agent loop (reason -> act -> observe,
repeated), instead of relying on the SDK's hidden automatic looping from
Phase 5. We turn automatic function calling off and drive each step
ourselves, so every reasoning/action step is visible and controllable.
"""

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

from retry_utils import call_with_retry
from tools import find_references, read_file, set_sandbox_root

TOOLS = {"read_file": read_file, "find_references": find_references}
MAX_STEPS = 6
MODEL = "gemini-flash-lite-latest"


def run_agent(client: genai.Client, question: str) -> str:
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]

    config = types.GenerateContentConfig(
        tools=[read_file, find_references],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    for step in range(1, MAX_STEPS + 1):
        response = call_with_retry(
            lambda: client.models.generate_content(model=MODEL, contents=contents, config=config)
        )

        model_turn = response.candidates[0].content
        contents.append(model_turn)

        function_calls = [p.function_call for p in model_turn.parts if p.function_call]

        if not function_calls:
            return response.text

        print(f"--- step {step}: model requested {len(function_calls)} tool call(s) ---")

        response_parts = []
        for fc in function_calls:
            args = dict(fc.args)
            print(f"  {fc.name}({args})")
            try:
                result = TOOLS[fc.name](**args)
                func_response = {"result": result}
            except Exception as e:
                func_response = {"error": str(e)}
                print(f"    -> error: {e}")

            response_parts.append(types.Part.from_function_response(name=fc.name, response=func_response))

        contents.append(types.Content(role="user", parts=response_parts))

    return "(gave up after max steps without a final answer)"


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    set_sandbox_root("target_repos/click")

    question = "What functions elsewhere in the codebase call make_str, and what are they using it for?"
    answer = run_agent(client, question)

    print("\n=== Final answer ===")
    print(answer)
