"""
Phase 14: the unified answering engine — try the fast, citation-backed
path first (repo-wide hybrid retrieval over Phase 13's full-repo index);
escalate to the tool-digging agent only if the fast path itself reports
it didn't have enough information.

The escalation path never mixes response_schema and tools in the same
Gemini call: the agent is allowed to investigate freely with tools, and
only afterward does one separate, tools-free call format its findings
into the same cited-answer shape the fast path produces.
"""

from typing import Callable, Literal, Optional

from google.genai import types
from pydantic import BaseModel

from config import ANSWER_MODEL
from agent_loop import CaseStep, run_agent_capture
from qa import Citation, GroundedAnswer
from repo_qa import fast_path
from retry_utils import call_with_retry
from tools import make_tools



class EngineAnswer(BaseModel):
    answer: str
    citations: list[Citation]
    path: Literal["fast", "escalated"]
    case_notes: list[CaseStep]


def escalated_path(
    client,
    question: str,
    repo_path: str,
    on_step: Optional[Callable[[CaseStep], None]] = None,
) -> EngineAnswer:
    read_file, find_references = make_tools(repo_path)
    raw_text, evidence, steps = run_agent_capture(
        client, question, (read_file, find_references), on_step=on_step
    )

    evidence_block = "\n\n".join(evidence) if evidence else "(no tool calls were made)"

    format_prompt = f"""You investigated a codebase and gathered findings below. Turn them into a
final answer with citations, using ONLY the evidence actually shown here — never invent a
file, function name, or line number that doesn't appear in it. Every citation must include
the exact file path that evidence came from (visible in the read_file/find_references
results below), not just the function name and line range.

Question: {question}

Your investigation notes:
{raw_text}

Raw evidence gathered during the investigation:
{evidence_block}
"""

    response = call_with_retry(
        lambda: client.models.generate_content(
            model=ANSWER_MODEL,
            contents=format_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GroundedAnswer,
            ),
        )
    )
    result = response.parsed
    return EngineAnswer(answer=result.answer, citations=result.citations, path="escalated", case_notes=steps)


def answer_question(
    client,
    repo_index,
    question: str,
    repo_path: str,
    on_step: Optional[Callable[[CaseStep], None]] = None,
) -> EngineAnswer:
    fast = fast_path(client, repo_index, question)

    # Escalate when the fast path says it lacked context, cited nothing, or
    # the question needs every usage of something: 5 retrieved chunks can't
    # prove a list of callers is complete, but the agent's find_references
    # searches the whole repo. In the eval the fast path called itself
    # "sufficient" on all 4 such questions and got none fully right.
    if fast is None:
        raise RuntimeError("fast path returned no parseable answer")
    if fast.sufficient and fast.citations and not fast.needs_every_usage:
        return EngineAnswer(answer=fast.answer, citations=fast.citations, path="fast", case_notes=[])

    return escalated_path(client, question, repo_path, on_step=on_step)
