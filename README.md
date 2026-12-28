# trace.

Ask questions about an unfamiliar Python codebase and get answers that point to the exact
file and lines they came from. Click a citation and the code lights up.

**Try it:** https://trace-ten-alpha.vercel.app (the free server sleeps when idle, so the first
visit can take about a minute to wake it).

<!-- Phase 10: demo GIF, architecture diagram -->

## How it works

1. **Index:** a GitHub repo is cloned and every function, method and class is cut into its own
   piece (with Python's `ast` module), embedded with Gemini and stored in ChromaDB.
2. **Search:** a question runs two searches, by meaning (embeddings) and by keyword (BM25), and
   the results are merged with reciprocal rank fusion.
3. **Answer:** a fast path answers from the top 5 pieces with citations. If they aren't enough,
   or the question needs every caller of something, a tool-using agent takes over: it reads files
   and searches references across the whole repo, then answers.

The reasoning behind each choice is in [DECISIONS.md](DECISIONS.md).

## Results

30 hand-checked questions over 3 repos (click, markupsafe, fastapi): 21 lookups, 5 that span
several files and 4 "who calls X". Each has a gold file, gold lines and a reference answer.
"Before" is the first run, and "after" is after the fixes the eval pointed to. Details in
[DECISIONS.md](DECISIONS.md) section 8.

**Finding the code** (is the gold code among the top 5 results? Whole-class results are left
out, because a 4,000-line class "contains" almost any line):

| Search | Before | After |
|---|---|---|
| Meaning only (embeddings) | 87% | 93% |
| Keywords only (BM25) | 63% | 80% |
| **Both, merged (what Trace uses)** | **80%** | **97%** |

**Answering** (correct as graded by an LLM judge; cited lines overlap the gold lines):

| Mode | Correct | Partly correct | Cites the right lines | Median time | Model calls |
|---|---|---|---|---|---|
| Fast path only | 83% → 77% | 10% → 20% | 77% → 90% | 1.5 s | 1.0 |
| **Fast path, agent when needed (Trace)** | **83% → 87%** | 17% → 13% | **70% → 93%** | **1.6 s** | 1.4 |
| Agent every time | 100% → 93% | 0% → 7% | 80% → 93% | 11.4 s | 4.4 |

- "Who calls X" questions went from 0% to 75% correct, now that they always go to the agent.
- Trace uses the agent on 10% of questions, so it's nearly as fast as the fast path alone and
  close to the always-agent mode in accuracy, at a third of the model calls.
- No answer is graded incorrect in Trace's mode, before or after.
- **Read small changes with care:** one question is 3.3 points, and the model doesn't give the
  same answer every run. The drops above are all "correct" becoming "partly correct" because one
  detail was missing; none became wrong. The median times "before" are left out because they
  included waiting for retries.
- **Later change:** code outside functions and classes (settings, constants) is now indexed
  too. Re-measured: search unchanged, Trace's mode still 87% correct, cited lines 97%. None of the
  30 questions is about such code, so its benefit is checked by hand in DECISIONS.md.

## Run it locally

Needs Python 3.12, Node.js and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
echo "GEMINI_API_KEY=your-key-here" > .env
.venv/bin/uvicorn backend.main:app --port 8000
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173 and paste a GitHub repo link.

## Limitations

Trace is a portfolio project built on Gemini's free tier. These are the limits I know about, and
why they exist.

**Scope**
- **Python only.** Code is split with Python's built-in `ast` parser. Other languages would need a
  multi-language parser such as tree-sitter. You can add and browse a JavaScript repo, but
  questions about it won't find anything.
- **At most 40 files (2 MB) indexed per repo.** The free tier allows 1,000 embeddings a day,
  shared by everyone using the app, and a big repo can need several thousand. Files left out are
  listed in the app. Tests, docs and example folders are skipped first. The agent's tools can
  still read files that weren't indexed, but plain search won't find them.

**Accuracy**
- **The eval is small and optimistic.** 30 hand-checked questions over 3 repos, and several fixes
  were made after seeing results on those same questions. Expect lower accuracy on new
  questions.
- **The grader is the same model as the answerer.** The stronger judge model was constantly
  overloaded, so answers are graded by the same model family that wrote them, which can be
  lenient. A 10-answer hand check agreed with it, but that's a small sample.
- **Big-picture questions are weak.** Trace is built for "how does X work" and "where is Y". An
  answer sees the top 5 code pieces or at most 6 agent steps, which isn't enough for "explain
  the whole architecture".
- **Untested on large repos.** With the 40-file cap lifted, picking the right 5 pieces out of
  tens of thousands is much harder than out of a few hundred.

**Running it for many people**
- **Repos don't update.** A repo is cloned once and never pulled again, so answers can describe
  old code.
- **One server, memory-based state.** The keyword index lives in memory, and conversations live
  only in your browser tab. The repo list is rebuilt from disk at startup, but this design
  doesn't spread across several servers.
- **No accounts.** Every added repo is visible to everyone. Limits are per IP address (30
  questions an hour, 3 new repos a day) to protect the shared quota.
- **Answers arrive all at once.** An agent investigation takes 10 to 15 seconds, and its steps are
  shown when it finishes, not live.
