"""
Phase 10: a manual ReAct-style agent loop (reason -> act -> observe,
repeated), instead of relying on the SDK's hidden automatic looping from
Phase 5. We turn automatic function calling off and drive each step
ourselves, so every reasoning/action step is visible and controllable.

Phase 14: run_agent_capture() is the same loop, but captures each step
as structured data (CaseStep) instead of printing it, and accumulates
every tool's raw result as "evidence" — so a later call can quote
exactly what was found rather than trusting the agent's own paraphrase.
run_agent() is now a thin wrapper around it for existing CLI use.
"""

import os
from pathlib import Path
from typing import Callable, Optional

from dotenv import load_dotenv

from google import genai
from google.genai import types
from pydantic import BaseModel

from config import ANSWER_MODEL
from retry_utils import call_with_retry
from tools import find_references, read_file, set_sandbox_root

MAX_STEPS = 6


class CaseStep(BaseModel):
    tool_name: str
    args: dict
    result_summary: str  # short preview — the full result lives in `evidence`


def run_agent_capture(
    client: genai.Client,
    question: str,
    tools: tuple,
    on_step: Optional[Callable[[CaseStep], None]] = None,
    max_steps: int = MAX_STEPS,
) -> tuple[str, list[str], list[CaseStep]]:
    """Returns (final_text, evidence, steps). `tools` is a (read_file,
    find_references) pair — bound closures from tools.make_tools() for
    server use, or the module-level functions for CLI use."""
    tool_fns = {fn.__name__: fn for fn in tools}

    contents = [types.Content(role="user", parts=[types.Part.from_text(text=question)])]
    config = types.GenerateContentConfig(
        tools=list(tools),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    evidence: list[str] = []
    steps: list[CaseStep] = []

    for _ in range(max_steps):
        response = call_with_retry(
            lambda: client.models.generate_content(model=ANSWER_MODEL, contents=contents, config=config)
        )

        model_turn = response.candidates[0].content
        contents.append(model_turn)

        function_calls = [p.function_call for p in model_turn.parts if p.function_call]

        if not function_calls:
            return response.text, evidence, steps

        response_parts = []
        for fc in function_calls:
            args = dict(fc.args)
            try:
                result = tool_fns[fc.name](**args)
                func_response = {"result": result}
                result_str = str(result)
                evidence.append(f"{fc.name}({args}) -> {result_str}")
                summary = summarize_result(fc.name, result)
            except Exception as e:
                func_response = {"error": str(e)}
                result_str = f"ERROR: {e}"
                evidence.append(f"{fc.name}({args}) -> {result_str}")
                summary = result_str

            step = CaseStep(tool_name=fc.name, args=args, result_summary=summary)
            steps.append(step)
            if on_step:
                on_step(step)

            response_parts.append(types.Part.from_function_response(name=fc.name, response=func_response))

        contents.append(types.Content(role="user", parts=response_parts))

    return "(gave up after max steps without a final answer)", evidence, steps


def summarize_result(tool_name: str, result) -> str:
    """One readable line per step for the case notes shown to people.
    The full result still goes to the model (and into `evidence`)."""
    if tool_name == "find_references" and isinstance(result, list):
        if not result:
            return "No matches"
        places = [f"{Path(m['file']).name} line {m['line']}" for m in result[:4]]
        more = f", and {len(result) - 4} more" if len(result) > 4 else ""
        noun = "match" if len(result) == 1 else "matches"
        return f"{len(result)} {noun}: " + ", ".join(places) + more
    if tool_name == "read_file" and isinstance(result, str):
        return f"Read {result.count(chr(10)) + 1:,} lines"
    return str(result)[:200]


def run_agent(client: genai.Client, question: str) -> str:
    def print_step(step: CaseStep) -> None:
        print(f"  {step.tool_name}({step.args}) -> {step.result_summary}")

    text, _evidence, steps = run_agent_capture(
        client, question, (read_file, find_references), on_step=print_step
    )

    if steps:
        print(f"--- {len(steps)} tool call(s) made ---")

    return text


if __name__ == "__main__":
    load_dotenv()
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    set_sandbox_root("target_repos/click")

    question = "What functions elsewhere in the codebase call make_str, and what are they using it for?"
    answer = run_agent(client, question)

    print("\n=== Final answer ===")
    print(answer)
