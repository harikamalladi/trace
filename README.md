# Trace

**Ask a Python codebase anything. Every answer points to the lines it came from.**

Paste a GitHub repo and ask how something works. Trace finds the code, answers in plain words and
cites the exact file and lines. Click a citation and those lines light up next to the answer.

**[Try the live demo](https://trace-ten-alpha.vercel.app)** (the free server sleeps when idle, so the first visit can take a minute)

[![Trace answering "Which functions call make_str?" about click: the answer, the three steps it took, and the cited lines lit up in the code](docs/demo.jpg)](https://trace-ten-alpha.vercel.app)

## What it does

| | |
|---|---|
| **You ask** | Which characters does markupsafe escape, and what does it replace them with? |
| **Trace answers** | MarkupSafe escapes `&`, `>`, `<`, `'` and `"`, replacing them with `&amp;`, `&gt;`, `&lt;`, `&#39;` and `&#34;`. |
| **It cites** | `src/markupsafe/_native.py`, lines 3–7 |
| **It took** | 1.2 seconds and one model call |

Some questions can't be answered from a few pieces of code. Ask *"Which functions call make_str?"*
and Trace notices it needs every caller, not just the ones it happened to find. So it
investigates: it searches the whole repo for `make_str`, reads the files that use it, and answers
with each call site. Its steps are shown under the answer, as in the picture above.

Next to the chat is the repo itself: browse any file, and the ones an answer cited are marked.

## How it works

```mermaid
flowchart LR
    R[GitHub repo] -->|split into functions and classes| I[(Index)]
    Q[Your question] --> S[Search by meaning and by keyword]
    I --> S
    S -->|top 5 pieces| F[Quick answer]
    F -->|enough| A[Answer with citations]
    F -->|not enough, or needs every caller| G[Investigate: search the repo, read files]
    G --> A
```

1. **Index.** The repo is cloned and split into functions, methods, classes and module-level
   code with Python's own parser (`ast`), so every piece has an exact line range. Each piece is
   embedded with Gemini and stored in ChromaDB.
2. **Search.** A question runs two searches: by meaning (embeddings) and by keyword (BM25, which
   also matches parts of names, so `resolve` finds `resolve_command`). The two rankings are
   merged with reciprocal rank fusion.
3. **Answer.** One model call answers from the top 5 pieces and says whether they were enough.
   If they weren't, or the question needs every caller of something, an agent takes over. It
   can search the whole repo for a name and read whole files, for up to 6 steps, then answers.

Most questions take the quick path: in the eval, the agent was needed for 1 question in 10.

## Results

30 hand-checked questions over three repos (click, markupsafe and FastAPI), each with the
correct file, lines and a reference answer. 21 are lookups, 5 span several files and 4 ask who
calls something.

**Finding the code:** how often the right lines were among the top 5 pieces.

| Meaning only | Keyword only | **Both, merged (Trace)** |
|---|---|---|
| 93% | 80% | **97%** |

**Answering:**

| | Quick answer only | **Trace** | Agent every time |
|---|---|---|---|
| Correct | 77% | **87%** | 93% |
| Partly correct | 20% | 13% | 7% |
| Cites the right lines | 90% | **97%** | 93% |
| Median time | 1.5 s | **about 2–3 s** | 11.4 s |
| Model calls per question | 1.0 | **1.4** | 4.4 |

Trace comes close to investigating every time, at a third of the model calls and a fraction of
the time. No answer was graded wrong; the misses left out a detail.

The eval also drove the fixes. The first run found the right lines 80% of the time and answered
"who calls X" questions 0% correctly. After the fixes it was 97% and 75%. The full story is in
[DECISIONS.md](DECISIONS.md).

**Read these numbers with care:** 30 questions is small, one question is about 3 points, and the
fixes were made after seeing results on these same questions. Answers were graded by a Gemini
model against the reference answers; a hand check of 10 agreed with it.

## What it can't do (yet)

- **Python only.** Other languages would need a different parser, such as tree-sitter.
- **40 files per repo.** Gemini's free tier allows 1,000 embeddings a day, shared by everyone, so
  Trace indexes the 40 most likely source files and skips tests, docs and examples. The app shows
  what was left out, and the agent can still read any file.
- **Focused questions work best.** "How does X work" and "who calls Y" are its strength.
  "Explain the whole architecture" needs more than 5 pieces or 6 steps.
- **The demo is shared.** Each visitor can ask 30 questions an hour and add 3 new repos a day.
  Added repos are cloned once, aren't updated, and disappear when the free server restarts.

## Run your own copy

You need Python 3.12, Node.js and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/harikamalladi/trace.git
cd trace
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
echo "GEMINI_API_KEY=your-key-here" > .env
.venv/bin/uvicorn backend.main:app --port 8000
```

Then, in a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173 and paste a GitHub link, such as `https://github.com/pallets/click`.

**With Docker:** the image comes with the three demo repos already indexed. Their embeddings are
downloaded from the [`demo-data` release](https://github.com/harikamalladi/trace/releases/tag/demo-data)
and checked against a fingerprint, so the server starts without spending any quota.

```bash
docker build -t trace .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env trace
```

Settings:

| Setting | Where | What it does |
|---|---|---|
| `GEMINI_API_KEY` | backend | your Gemini key |
| `ALLOWED_ORIGINS` | backend | sites allowed to call the backend from a browser, such as `https://your-site.vercel.app` |
| `VITE_API_BASE` | frontend build | the backend's address, when it runs somewhere else |

The live demo runs the Docker image on Render and the frontend on Vercel.

## How it was built

- **Measured, then fixed.** Each of these was found by the eval, not guessed:
  - FastAPI is mostly `async def`, which the first version skipped, so most of FastAPI was invisible.
  - Whole classes made huge pieces (FastAPI's `APIRouter` is 4,600 lines) that matched almost any
    question. Classes now keep only their header.
  - "Who calls X" scored 0%: the quick answer saw two callers and assumed that was all of them.
    Those questions now always go to the agent.
  - The model counted lines to cite them and was often 3 lines off. Now every line it sees
    carries its number.
- **Safety:** code from a repo is treated as data, never as instructions. This is tested with
  planted comments that say "ignore all previous instructions". The agent's tools can't read
  outside the repo.
- Every choice, including the wrong turns, is in [DECISIONS.md](DECISIONS.md).

| Folder | |
|---|---|
| `script/` | the engine: splitting code, embeddings, search, answering, agent tools |
| `backend/` | the FastAPI server |
| `frontend/` | the React app |
| `eval/` | the 30 frozen questions, the eval and every result |
| `deploy/` | fetches the demo data while the Docker image is built |

## Licence

The code is under the [MIT licence](LICENSE): use it, change it and share it, also commercially,
as long as you keep the copyright notice.

## Credits

- Demo repos: [click](https://github.com/pallets/click) and [MarkupSafe](https://github.com/pallets/markupsafe)
  by Pallets (BSD-3-Clause), [FastAPI](https://github.com/fastapi/fastapi) by Sebastián Ramírez (MIT)
- Models: Gemini `gemini-flash-lite-latest` and `gemini-embedding-001` by Google
- Fonts: Schibsted Grotesk and Martian Mono, SIL Open Font License

Made by [Harika Malladi](https://github.com/harikamalladi).
