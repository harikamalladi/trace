# trace.

Ask questions about an unfamiliar Python codebase and get answers that point to the exact
file and lines they came from. Click a citation and the code lights up.

<!-- Phase 10: demo GIF, live link, architecture diagram, results table -->

## How it works

1. **Index:** a GitHub repo is cloned and every function, method and class is cut into its own
   piece (with Python's `ast` module), embedded with Gemini and stored in ChromaDB.
2. **Search:** a question runs two searches, by meaning (embeddings) and by keyword (BM25), and
   the results are merged with reciprocal rank fusion.
3. **Answer:** a fast path answers from the top 5 pieces with citations. If they aren't enough,
   or the question needs every caller of something, a tool-using agent takes over: it reads files
   and searches references across the whole repo, then answers.

The reasoning behind each choice is in [DECISIONS.md](DECISIONS.md).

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
- **Code outside functions and classes isn't indexed yet.** Module-level settings, constants and
  setup code (`app = FastAPI()`) are invisible to search. A fix is in progress.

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
- **Repos are named by repo only, not owner** (`click`, not `pallets/click`). Two different
  repos with the same name would collide. A fix is in progress.
- **One server, memory-based state.** The keyword index lives in memory, and conversations live
  only in your browser tab. The repo list is rebuilt from disk at startup, but this design
  doesn't spread across several servers.
- **No accounts.** Every added repo is visible to everyone. Limits are per IP address (30
  questions an hour, 3 new repos a day) to protect the shared quota.
- **Answers arrive all at once.** An agent investigation takes 10 to 15 seconds, and its steps are
  shown when it finishes, not live.
