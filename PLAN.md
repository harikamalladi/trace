# Trace: plan

Work done before this plan (old phases 0–17): chunking, embeddings, ChromaDB, hybrid retrieval, grounded Q&A
with citations, tools, ReAct agent loop, guardrail tests, multi-repo support, whole-repo indexing, the unified
answering engine (fast path + escalation), the FastAPI backend and the React frontend. See `git log`.

Each phase below ends in a commit and a short code walkthrough.

## Phase 1: Back up to GitHub
- Create an empty GitHub repo, add it as the remote, push.
- Check first that `.env`, `chroma_store/` and `target_repos/` can't be uploaded.

## Phase 2: Fix indexing before measuring it
- `chunk_code.py`: also pick up `async def` functions and methods (FastAPI is mostly async, so they're skipped today).
- `indexer.py`: skip `docs_src/`, so FastAPI's tutorial snippets don't use up the 40-file budget.
- Stop silent fallbacks: files the indexer can't read are reported, not quietly skipped.
- Clone `fastapi` as the third test repo, next to `click` and `markupsafe`.
- Put the Gemini model names in one `script/config.py` (today they're copied into 4 files).

## Phase 3: Ground-truth questions
- `eval/questions.json`: 30 questions, 10 per repo. Each has the gold file, the gold line range and a short reference answer.
- A mix of easy lookups, "who calls X" questions (should escalate) and questions that cover several files.
- Claude drafts them from the real code; I review every one. Then they're frozen.
- **Frozen on 2026-12-26** after review. Any later fix gets recorded in DECISIONS.md.

## Phase 4: `eval.py`
- The engine can run in different modes: retrieval = semantic / bm25 / hybrid; escalation = never / auto / always.
- Scores for each question:
  - right file cited
  - cited lines overlap the gold range
  - answer correct (LLM judge; I spot-check 10 by hand)
  - escalated or not
  - latency
  - number of LLM calls
- Rate-limited, saves results to disk as it goes, resumes after a quota cutoff.

## Phase 5: Results table
- Retrieval rows (no answers generated): semantic only, BM25 only, hybrid RRF. Score = recall@5, meaning whether the gold code is in the top 5.
- Answer rows (full scoring): fast path only, fast path + escalation (what Trace does today), always agent.

## Phase 6: DECISIONS.md
- Claude drafts it from the code, using numbers from the results where possible.
- I read it and flag anything I can't explain; we go through those together.

## Phase 7: Frontend redesign
- A signature color palette (I research and pick the exact colors). The starting idea is "luminol blue": a deep blue-black base with an electric cyan glow.
- Dynamic, sleek, beautiful. Mockup first, then the theme, then one component at a time.

## Phase 8: Ship it
- **Backend:** Docker on Render. The 3 demo repos and their embeddings are built into the image, and their in-memory index is rebuilt at startup (this also fixes "a restart forgets every repo").
- **Safety:** public `https://github.com/owner/repo` URLs only, a repo size cap and a per-visitor rate limit.
- **Frontend:** Vercel, with the API address set through `VITE_API_BASE`.
- **Secrets:** the Gemini key is set as a Render environment variable.

## Phase 9 (only if time is left): Live agent steps over SSE
- The UI shows each investigation step as it happens, instead of "Thinking…".

## Phase 10: README
- one-line pitch
- demo GIF
- live link
- architecture diagram
- results table
- how to run
- known limitations
