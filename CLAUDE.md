# Trace: notes for Claude

Trace is an AI agent that investigates unfamiliar Python codebases. You add a GitHub repo, ask a question,
and get an answer with clickable citations to the exact file and lines. Under the hood: ast chunking,
Gemini embeddings in ChromaDB, hybrid retrieval (semantic + BM25, merged with RRF), a fast path that
escalates to a tool-using ReAct agent when it lacks context, a FastAPI backend and a React frontend.
See PLAN.md for the phases and DECISIONS.md (once written) for the design choices.

## How to work with me
I'm a beginner in tech and AI engineering, learning while building. I know C++; Python is new to me.
I'm on a MacBook (Apple M5).
- Before each phase: explain what we're building, why, and how, in simple words. Assume no prior knowledge.
- Explain every new term the first time it appears (one or two sentences).
- Build in small steps. After each step, tell me what changed and why in 3-4 lines.
- After each phase: walk me through the 2-3 most important pieces of code, line by line, simply.
  (No check questions: dropped for this final stage of the project.)
- When there's a design choice, explain the options and why we picked one, and add it to DECISIONS.md.
- Never hide errors with silent fallbacks. If something fails, tell me plainly.
- Show me evidence that things work (test output, command results), not just "it works".
- Commit to git after every working step with a clear message.

## Project rules
- Secrets: `GEMINI_API_KEY` lives only in `.env` (git-ignored) or in Render's/Vercel's environment variables.
  Never put it in code, logs, commits or test files.
- Gemini is on the free tier. Every LLM script must be rate-limited, cache its results to disk and be able to resume.
- The eval questions (`eval/questions.json`) are frozen once I've reviewed them. Never edit a question or its
  gold answer to make a result look better; if one is genuinely wrong, say so and record the fix in DECISIONS.md.
- `target_repos/` and `chroma_store/` are data, not our code: they stay git-ignored.

## Project commands
Run from the project root (`~/trace`).
- `.venv/bin/python --version`: shows the project's Python (3.12)
- `.venv/bin/pip install <package>` then `.venv/bin/pip freeze > requirements.txt`: adds a dependency
- `.venv/bin/uvicorn backend.main:app --reload --port 8000`: runs the backend (needs GEMINI_API_KEY in .env)
- `cd frontend && npm run dev`: runs the frontend at http://localhost:5173 (needs the backend running)
- `.venv/bin/python script/test_answer_engine.py`: smoke test of the answering engine (calls Gemini)
- `.venv/bin/python script/test_injection.py`: prompt-injection guardrail tests (calls Gemini)
- `.venv/bin/python script/test_vector_store.py`: ChromaDB storage and caching test
