"""
Phase 4: score Trace against the frozen questions in eval/questions.json.

Two kinds of config:
  Retrieval configs (no answer is generated, only the search is scored):
    semantic   top 5 chunks from embedding search alone
    bm25       top 5 chunks from keyword search alone
    hybrid     top 5 after merging both with RRF (what Trace uses)
  Answer configs (full answer, scored on citations + an LLM judge):
    fast_only      fast path's answer, never escalate
    fast_escalate  fast path, escalate to the agent if it says it lacks context (what Trace does)
    agent_always   skip the fast path, always run the tool-using agent

Usage (from ~/trace):
  .venv/bin/python eval/eval.py <config> [--limit N]
  .venv/bin/python eval/eval.py --summary
  .venv/bin/python eval/eval.py --spot-check <answer config>

Each finished question is saved to eval/results/<config>.json straight away,
so a run stopped by a quota error picks up where it left off when re-run.
"""

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Literal

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent / "script"))

from dotenv import load_dotenv  # noqa: E402
from google import genai  # noqa: E402
from google.genai import errors, types  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from answer_engine import answer_question, escalated_path  # noqa: E402
from config import ANSWER_MODEL, EMBED_MODEL, JUDGE_MODEL  # noqa: E402
from hybrid_retrieval import bm25_ranked_ids, hybrid_search  # noqa: E402
from paths import PROJECT_ROOT, TARGET_REPOS_DIR  # noqa: E402
from repo_qa import CANDIDATE_POOL, TOP_K, fast_path  # noqa: E402
from repo_registry import build_repo_index  # noqa: E402
import retry_utils  # noqa: E402
from retry_utils import call_with_retry  # noqa: E402
from vector_store import chunk_id, query  # noqa: E402

RETRIEVAL_CONFIGS = ["semantic", "bm25", "hybrid"]
ANSWER_CONFIGS = ["fast_only", "fast_escalate", "agent_always"]
RESULTS_DIR = EVAL_DIR / "results"
QUESTION_VEC_CACHE = EVAL_DIR / "cache" / "question_embeddings.json"  # git-ignored

# Free-tier requests-per-minute limits, with some headroom: the minimum
# number of seconds between two generate calls to the same model.
MIN_GAP_SECONDS = {ANSWER_MODEL: 4.5, JUDGE_MODEL: 7.0}


# ---------------------------------------------------------------------------
# Counting + pacing wrapper around the Gemini client
# ---------------------------------------------------------------------------

class CallStats:
    def __init__(self):
        self.llm_calls = 0  # successful generate calls (a retried call counts once)
        self.embed_calls = 0
        self.paced_seconds = 0.0  # time we deliberately slept; left out of latency


class _CountingModels:
    def __init__(self, models, stats: CallStats, vec_cache: dict | None = None):
        self._models = models
        self._stats = stats
        self._vec_cache = vec_cache or {}
        self._last_call: dict[str, float] = {}

    def _pace(self, model: str) -> None:
        gap = MIN_GAP_SECONDS.get(model, 4.5)
        last = self._last_call.get(model)
        if last is not None:
            wait = gap - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
                self._stats.paced_seconds += wait
        self._last_call[model] = time.monotonic()

    def generate_content(self, *, model, **kwargs):
        self._pace(model)
        response = self._models.generate_content(model=model, **kwargs)
        self._stats.llm_calls += 1
        return response

    def embed_content(self, **kwargs):
        # Question embeddings are deterministic, and the retrieval configs
        # already saved them, so reuse them instead of spending the free
        # tier's 1,000 embed requests a day. Still counted as a call, since
        # the real engine makes it (latency is ~0.3s lower than live).
        cached = self._vec_cache.get(f"{kwargs.get('model')}::{kwargs.get('contents')}")
        if cached is not None:
            response = types.EmbedContentResponse(embeddings=[types.ContentEmbedding(values=cached)])
        else:
            response = self._models.embed_content(**kwargs)
        self._stats.embed_calls += 1
        return response


class CountingClient:
    """Looks like a genai.Client to the engine code (it only uses
    client.models.generate_content / embed_content) but counts every call."""

    def __init__(self, client: genai.Client, stats: CallStats, vec_cache: dict | None = None):
        self.models = _CountingModels(client.models, stats, vec_cache)


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def normalize_file(path: str, repo: str) -> str:
    """Citations can name a file as an absolute path, as
    'target_repos/<repo>/src/x.py' or as 'src/x.py'. Reduce all of them to
    the path relative to the repo root, which is how gold files are written."""
    marker = f"target_repos/{repo}/"
    if marker in path:
        path = path.split(marker, 1)[1]
    return path.removeprefix("./")


def overlaps(start: int, end: int, gold: dict) -> bool:
    return start <= gold["end"] and end >= gold["start"]


def score_spans(spans: list[dict], q: dict) -> dict:
    """spans: [{file, start, end}] already normalized. Returns
    file_hit (a span names a gold file), line_hit (a span overlaps a gold
    range in the same file) and gold_coverage (share of gold ranges hit)."""
    gold_files = {g["file"] for g in q["gold"]}
    file_hit = any(s["file"] in gold_files for s in spans)
    hit_golds = [
        g for g in q["gold"]
        if any(s["file"] == g["file"] and overlaps(s["start"], s["end"], g) for s in spans)
    ]
    return {
        "file_hit": file_hit,
        "line_hit": bool(hit_golds),
        "gold_coverage": round(len(hit_golds) / len(q["gold"]), 3),
    }


class JudgeVerdict(BaseModel):
    verdict: Literal["correct", "partial", "incorrect"]
    reason: str


def judge(client, q: dict, answer: str) -> JudgeVerdict:
    prompt = f"""You are grading an answer to a question about a Python codebase.
Compare the candidate answer with the reference answer, which is known to be right.

- "correct": the candidate states the reference's key facts and contradicts none of them. Extra detail is fine if it isn't wrong.
- "partial": the candidate gets some key facts right but misses or garbles others.
- "incorrect": the candidate misses the main point, contradicts the reference, or says it can't answer.

Question: {q["question"]}

Reference answer: {q["reference_answer"]}

Candidate answer: {answer}
"""
    response = call_with_retry(
        lambda: client.models.generate_content(
            model=JUDGE_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=JudgeVerdict,
            ),
        )
    )
    if response.parsed is None:
        raise RuntimeError(f"judge returned no parseable verdict: {response.text!r}")
    return response.parsed


# ---------------------------------------------------------------------------
# Running one question
# ---------------------------------------------------------------------------

def load_vec_cache() -> dict:
    if QUESTION_VEC_CACHE.exists():
        return json.loads(QUESTION_VEC_CACHE.read_text())
    return {}


def question_vector(client, question: str, cache: dict) -> list[float]:
    key = f"{EMBED_MODEL}::{question}"
    if key not in cache:
        resp = call_with_retry(lambda: client.models.embed_content(model=EMBED_MODEL, contents=question))
        cache[key] = resp.embeddings[0].values
        save_json(QUESTION_VEC_CACHE, cache)
    return cache[key]


def run_retrieval(config: str, q: dict, idx, client, vec_cache: dict) -> dict:
    by_id = {chunk_id(c): c for c in idx.chunks}
    start = time.perf_counter()
    slept_before = retry_utils.retry_sleep_seconds

    if config in ("semantic", "hybrid"):
        q_vec = question_vector(client, q["question"], vec_cache)
        # Only ids that belong to the repo's current chunks count; the
        # collection can still hold chunks from files no longer indexed.
        semantic_ids = [m["id"] for m in query(idx.collection, q_vec, top_k=CANDIDATE_POOL) if m["id"] in by_id]
    if config in ("bm25", "hybrid"):
        bm25_ids = bm25_ranked_ids(idx.bm25_index, idx.chunks, q["question"], top_k=CANDIDATE_POOL)

    if config == "semantic":
        top = [by_id[i] for i in semantic_ids[:TOP_K]]
    elif config == "bm25":
        top = [by_id[i] for i in bm25_ids[:TOP_K]]
    else:
        top = [c for _, c in hybrid_search(semantic_ids, bm25_ids, idx.chunks, top_k=TOP_K)]

    # retry waits (429/503 backoff) are the free tier's queue, not search time
    latency = time.perf_counter() - start - (retry_utils.retry_sleep_seconds - slept_before)
    spans = [
        {"file": normalize_file(c.file, q["repo"]), "start": c.lineno, "end": c.end_lineno, "name": c.name, "type": c.type}
        for c in top
    ]
    scores = score_spans(spans, q)
    # A whole-class chunk overlaps every line inside the class, so it "hits"
    # almost any gold range there. Also score with class chunks left out.
    scores_no_class = score_spans([s for s in spans if s["type"] != "class"], q)
    return {
        **scores,
        "line_hit_without_class_chunks": scores_no_class["line_hit"],
        "top_chunks": spans,
        "latency_s": round(latency, 2),
    }


def run_answer(config: str, q: dict, idx, raw_client, vec_cache: dict) -> dict:
    stats = CallStats()
    client = CountingClient(raw_client, stats, vec_cache)
    start = time.perf_counter()
    slept_before = retry_utils.retry_sleep_seconds

    sufficient = None
    if config == "fast_only":
        fast = fast_path(client, idx, q["question"])
        if fast is None:
            raise RuntimeError("fast path returned no parseable answer")
        answer, citations, path, sufficient = fast.answer, fast.citations, "fast", fast.sufficient
    elif config == "fast_escalate":
        result = answer_question(client, idx, q["question"], str(idx.repo_path))
        answer, citations, path = result.answer, result.citations, result.path
    else:
        result = escalated_path(client, q["question"], str(idx.repo_path))
        answer, citations, path = result.answer, result.citations, result.path

    retry_slept = retry_utils.retry_sleep_seconds - slept_before
    latency = time.perf_counter() - start - stats.paced_seconds - retry_slept
    llm_calls, embed_calls = stats.llm_calls, stats.embed_calls

    spans = [
        {"file": normalize_file(c.file, q["repo"]), "start": c.lineno, "end": c.end_lineno, "name": c.chunk_name}
        for c in citations
    ]
    verdict = judge(client, q, answer)  # counted separately: not part of the engine's cost

    return {
        **score_spans(spans, q),
        "judge": verdict.verdict,
        "judge_reason": verdict.reason,
        "judge_model": JUDGE_MODEL,
        "escalated": path == "escalated",
        "fast_said_sufficient": sufficient,
        "latency_s": round(latency, 2),
        "retry_wait_s": round(retry_slept, 1),  # left out of latency, kept visible here
        "llm_calls": llm_calls,
        "embed_calls": embed_calls,
        "answer": answer,
        "citations": spans,
    }


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def save_json(path: Path, data) -> None:
    """Write to a temp file then rename, so a crash mid-write can't leave
    a half-written results file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def load_questions() -> list[dict]:
    return json.loads((EVAL_DIR / "questions.json").read_text())


def results_path(config: str) -> Path:
    return RESULTS_DIR / f"{config}.json"


def load_results(config: str) -> dict:
    p = results_path(config)
    return json.loads(p.read_text())["results"] if p.exists() else {}


def check_pinned_commits() -> None:
    """Gold line numbers only mean something at the pinned commits."""
    import subprocess

    pinned = json.loads((EVAL_DIR / "repos.json").read_text())["repos"]
    for repo, info in pinned.items():
        head = subprocess.run(
            ["git", "-C", str(TARGET_REPOS_DIR / repo), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        if head != info["commit"]:
            sys.exit(f"{repo} is at {head[:10]}, but the gold answers need {info['commit'][:10]}. "
                     f"Check it out before running the eval.")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def run(config: str, limit: int | None) -> None:
    check_pinned_commits()
    load_dotenv(PROJECT_ROOT / ".env")
    raw_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    questions = load_questions()[:limit] if limit else load_questions()
    results = load_results(config)
    todo = [q for q in questions if q["id"] not in results]
    print(f"{config}: {len(results)} already done, {len(todo)} to run")

    if config in ANSWER_CONFIGS:
        rejudge_stale(config, results, raw_client)

    indexes = {}
    vec_cache = load_vec_cache()

    for q in todo:
        if q["repo"] not in indexes:
            try:
                idx = build_repo_index(TARGET_REPOS_DIR / q["repo"], q["repo"], raw_client)
            except (errors.ClientError, errors.ServerError) as e:
                print(f"\nSTOPPED indexing {q['repo']}: Gemini API error {e.code}: {e}\n"
                      f"Embeddings done so far are saved. Re-run the same command to resume.")
                sys.exit(1)
            print(f"  index {q['repo']}: {len(idx.chunks)} chunks "
                  f"({idx.progress.chunks_embedded} newly embedded), collection holds {idx.collection.count()}")
            indexes[q["repo"]] = idx
        idx = indexes[q["repo"]]

        try:
            if config in RETRIEVAL_CONFIGS:
                record = run_retrieval(config, q, idx, raw_client, vec_cache)
            else:
                record = run_answer(config, q, idx, raw_client, vec_cache)
        except (errors.ClientError, errors.ServerError) as e:
            # Quota or server trouble that outlasted the retries: stop, keep
            # what's done, and let a re-run resume. Not counted as a wrong answer.
            print(f"\nSTOPPED at {q['id']}: Gemini API error {e.code}: {e}\n"
                  f"{len(results)} results saved. Re-run the same command to resume.")
            sys.exit(1)
        except Exception as e:  # noqa: BLE001
            # The engine itself broke on this question. That's a real failure
            # a user would also hit, so it's recorded and scored as a miss,
            # with the error kept so it shows up in the summary.
            record = {"error": f"{type(e).__name__}: {e}", "file_hit": False, "line_hit": False,
                      "gold_coverage": 0.0, "judge": "incorrect" if config in ANSWER_CONFIGS else None}
            print(f"  {q['id']}: ENGINE ERROR {record['error']}")

        results[q["id"]] = record
        save_json(results_path(config), {"config": config, "results": results})
        line = f"  {q['id']}: file={record['file_hit']} lines={record['line_hit']}"
        if config in ANSWER_CONFIGS and "error" not in record:
            line += (f" judge={record['judge']} escalated={record['escalated']} "
                     f"llm_calls={record['llm_calls']} {record['latency_s']}s")
        print(line)

    print(f"done: {len(results)} results in {results_path(config).relative_to(PROJECT_ROOT)}")


def rejudge_stale(config: str, results: dict, raw_client) -> None:
    """If JUDGE_MODEL changed since an answer was graded, grade the saved
    answer again with the current judge, so every row of the table is graded
    by the same model. Trace itself is not re-run: its answer is kept as is."""
    questions = {q["id"]: q for q in load_questions()}
    stale = [k for k, r in results.items()
             if "error" not in r and r.get("judge_model", "gemini-flash-latest") != JUDGE_MODEL]
    if not stale:
        return
    print(f"  re-judging {len(stale)} saved answers with {JUDGE_MODEL}")
    client = CountingClient(raw_client, CallStats())
    for qid in stale:
        try:
            verdict = judge(client, questions[qid], results[qid]["answer"])
        except (errors.ClientError, errors.ServerError) as e:
            print(f"\nSTOPPED re-judging {qid}: Gemini API error {e.code}: {e}\nRe-run to resume.")
            sys.exit(1)
        old = results[qid]["judge"]
        results[qid].update(judge=verdict.verdict, judge_reason=verdict.reason, judge_model=JUDGE_MODEL)
        save_json(results_path(config), {"config": config, "results": results})
        print(f"  {qid}: judge {old} -> {verdict.verdict}")


def pct(values: list[bool]) -> str:
    return f"{100 * sum(values) / len(values):.0f}%" if values else "-"


def summary() -> None:
    questions = {q["id"]: q for q in load_questions()}
    print("Retrieval (top 5 chunks, no answer generated)")
    print(f"{'config':<14}{'n':>4}{'file@5':>9}{'lines@5':>9}{'lines@5 no class':>18}")
    for config in RETRIEVAL_CONFIGS:
        res = load_results(config)
        if not res:
            continue
        r = list(res.values())
        print(f"{config:<14}{len(r):>4}{pct([x['file_hit'] for x in r]):>9}{pct([x['line_hit'] for x in r]):>9}"
              f"{pct([x.get('line_hit_without_class_chunks', False) for x in r]):>18}")

    print("\nAnswers (judge: correct / partial / incorrect)")
    print(f"{'config':<15}{'n':>4}{'correct':>9}{'partial':>9}{'file':>7}{'lines':>7}"
          f"{'escal.':>8}{'med s':>7}{'avg calls':>11}{'errors':>8}")
    for config in ANSWER_CONFIGS:
        res = load_results(config)
        if not res:
            continue
        r = list(res.values())
        ok = [x for x in r if "error" not in x]
        lat = sorted(x["latency_s"] for x in ok)
        med = f"{lat[len(lat) // 2]:.1f}" if lat else "-"
        calls = f"{sum(x['llm_calls'] for x in ok) / len(ok):.1f}" if ok else "-"
        print(f"{config:<15}{len(r):>4}{pct([x['judge'] == 'correct' for x in r]):>9}"
              f"{pct([x['judge'] == 'partial' for x in r]):>9}{pct([x['file_hit'] for x in r]):>7}"
              f"{pct([x['line_hit'] for x in r]):>7}{pct([x.get('escalated', False) for x in ok]):>8}"
              f"{med:>7}{calls:>11}{len(r) - len(ok):>8}")

    # Per question type, for the config Trace actually ships.
    res = load_results("fast_escalate")
    if res:
        print("\nfast_escalate by question type (judge correct)")
        for qtype in ("lookup", "multi", "callers"):
            r = [v for k, v in res.items() if questions[k]["type"] == qtype]
            print(f"  {qtype:<8} n={len(r):<3} correct={pct([x['judge'] == 'correct' for x in r])}")


def spot_check(config: str) -> None:
    """Pick 10 judged answers at random (fixed seed, so it's repeatable) and
    write them to a Markdown file for a human to grade next to the judge."""
    questions = {q["id"]: q for q in load_questions()}
    res = {k: v for k, v in load_results(config).items() if "error" not in v}
    if len(res) < 10:
        sys.exit(f"need at least 10 answered questions in {config}, have {len(res)}")
    picked = sorted(random.Random(0).sample(sorted(res), 10))

    out = [f"# Judge spot-check: {config}\n",
           "For each one, read the reference and the answer, then write your own verdict "
           "(correct / partial / incorrect) on the 'Mine:' line.\n"]
    for qid in picked:
        q, r = questions[qid], res[qid]
        out += [f"## {qid}\n", f"**Question:** {q['question']}\n",
                f"**Reference:** {q['reference_answer']}\n", f"**Trace's answer:** {r['answer']}\n",
                f"**Judge:** {r['judge']}: {r['judge_reason']}\n", "**Mine:** \n"]
    path = EVAL_DIR / f"spot_check_{config}.md"
    path.write_text("\n".join(out))
    print(f"wrote {path.relative_to(PROJECT_ROOT)} ({len(picked)} answers)")


def main() -> None:
    # Print each line as it happens, even when the output is piped to a file.
    sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("config", nargs="?", choices=RETRIEVAL_CONFIGS + ANSWER_CONFIGS)
    parser.add_argument("--limit", type=int, help="only the first N questions (for a quick test)")
    parser.add_argument("--summary", action="store_true", help="print the results table")
    parser.add_argument("--spot-check", choices=ANSWER_CONFIGS, help="write 10 judged answers to check by hand")
    args = parser.parse_args()

    if args.summary:
        summary()
    elif args.spot_check:
        spot_check(args.spot_check)
    elif args.config:
        run(args.config, args.limit)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
