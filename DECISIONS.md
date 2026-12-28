# Trace: design decisions

Why Trace is built the way it is. Each entry says what we chose, what else we could have done,
and why. Where the eval measured something, the numbers are here too.

Eval numbers below use the 30 frozen questions in `eval/questions.json` (10 each from click,
markupsafe and fastapi). "Before" is the first full run, kept in `eval/results/v1_baseline/`.
The final "after" numbers are in the results table in the README.

---

## 1. Scope

### Python only
- **Chose:** only `.py` files are chunked, indexed and searched. The file browser shows every
  file, but answers only come from Python code.
- **Why:** Python's built-in `ast` module (it reads source code into a tree of functions and
  classes) gives exact, reliable boundaries for free. Supporting other languages would need
  `tree-sitter`, a parser library that handles many languages.
- **Cost:** a JavaScript or Go repo can be added and browsed, but questions about it won't work.
  This is listed as a limitation in the README.

### Index at most 40 files / 2 MB per repo
- **Chose:** `MAX_INDEX_FILES = 40` and `MAX_INDEX_BYTES = 2_000_000` in `indexer.py`.
- **Why:** Gemini's free tier allows 1,000 embedding requests a day, and every chunk is one
  request. A big repo would use a whole day's quota and still not finish.
- **Not silent:** files left out are listed with the reason (`over the 40-file limit`, a syntax
  error, ...) and the app shows "N left out".

### Skip FastAPI's `docs_src/` and other non-source folders
- **Why:** `docs_src/` holds hundreds of tiny tutorial snippets. Without skipping it, they used up
  the 40-file budget before the real `fastapi/` package was reached.

### Repos are stored by name, with the owner only when needed
- **Problem:** `github.com/pallets/click` and `github.com/someone-else/click` both became `click`,
  and the second one silently reused the first one's clone, so answers came from the wrong repo.
- **Chose:** keep the plain name when it's free or the existing clone came from the same URL
  (checked with `git config remote.origin.url`). Otherwise use `owner__repo`, shown as
  `owner/repo` in the app. GitHub usernames can't contain `_`, so `__` can't be ambiguous.
- **Why not always `owner__repo`:** renaming the existing folders changes the file paths inside
  every chunk's embedded text, so all ~1,300 stored chunks would need embedding again.

---

## 2. Chunking: how code is cut into pieces

### One chunk per function, method and class (with `ast`)
- **Chose:** top-level functions, classes and methods, including `async def`.
- **Instead of:** fixed-size text windows (for example every 50 lines).
- **Why:** a window cuts functions in half, so a search hit is often half an answer. A function
  is the unit a question is usually about, and its line range makes an exact citation.
- **Fix found while building the eval:** `async def` was missed at first. FastAPI is mostly
  async, so most of it was invisible.

### Class chunks keep only the header
- **Chose:** a class chunk holds the class line, docstring and attributes, stopping before the
  first method. The methods are already their own chunks.
- **Why (found by the eval):** whole-class chunks were huge (FastAPI's `APIRouter` is 4,600
  lines), so they "matched" almost any question about that class, and they made the line
  score look better than it was, because a 4,600-line chunk overlaps nearly any gold range
  inside it. Scored with class chunks left out (the honest measure), hybrid search went
  from 80% to 90% after this fix and the other retrieval fixes in section 4 together.

### Skip `@overload` stubs
- **Why:** they're type-hint copies of a function with no body. They took top search places away
  from the real implementation.

### Contextual headers in the embedded text
- **Chose:** the text sent to the embedding model starts with the file path and the chunk's
  kind and name, for example `# src/click/core.py` then `# method Group.resolve_command`.
- **Why:** a method's code never says which class it belongs to, or which file it's in. A question
  like "how does Group resolve a command" then had nothing to match on.
- **Side effect:** chunk ids are a hash of this text (sha256), so the same code always gets the
  same id, wherever the project folder sits on disk. Changing the header format meant every chunk
  had to be embedded again.

### Code outside functions and classes gets its own chunks
- **Problem:** only functions, methods and classes were chunked. Settings, constants and setup code
  at the top level of a file (`WIN = sys.platform.startswith("win")`, `app = FastAPI()`) were
  invisible to search.
- **Chose:** consecutive top-level statements are grouped into one "module" chunk, named after
  the variables they set (e.g. `CYGWIN, WIN, _ansi_re`). Any function, class or import between
  them starts a new group, and a group is cut at 60 lines. Imports, docstrings and import-only
  blocks (`if TYPE_CHECKING: import ...`) are skipped: they would only crowd out real code.
- **Cost:** 78 new chunks over the 3 demo repos (35 click, 3 markupsafe, 40 fastapi).
- **Measured:** search found the gold code exactly as often as before (hybrid 97%), and Trace's
  mode stayed at 87% correct, with cited lines up from 93% to 97%. Two answers improved and two
  lost a detail, which is normal run-to-run variation. The median time rose from 1.6 s to 2.8 s,
  but Gemini was returning overload errors during that run, so I can't tell how much of the rise
  is this change; the retries themselves are excluded.
- **The eval can't show the gain:** none of the 30 frozen questions is about module-level code.
  Checked by hand instead: "How does click detect that it is running on Windows?" and "What
  regular expression does click strip ANSI codes with?" are now answered correctly by the fast
  path, citing `_compat.py` lines 14 and 19. Before, that code wasn't in the index at all.
- Results before this change are kept in `eval/results/v2_postfix/`.

---

## 3. Embeddings and storage

### Gemini `gemini-embedding-001`, stored in ChromaDB
- **Embedding:** turning text into a list of numbers so that similar meanings end up close
  together. Searching then means finding the nearest lists of numbers.
- **ChromaDB:** a small database for those lists. It saves to disk (`chroma_store/`), one
  collection per repo, so nothing is embedded twice.
- **Pruning:** indexing deletes stored embeddings whose chunk no longer exists, so old versions
  of the code can't show up in results.

### Free-tier guardrails
- Each chunk is cut at 8,000 characters before embedding (the model reads about 2,048 tokens).
- Calls are paced to 50,000 characters a minute. 75,000 drew constant "429 too many requests"
  errors.
- Every Gemini call goes through `call_with_retry`: on a 429 or 503 it waits (10 s, 20 s, 40 s, ...)
  and tries again. Any other error stops immediately and is shown.

---

## 4. Retrieval: finding the right code

### Hybrid search: semantic + BM25, merged with RRF
- **Semantic search** compares meanings (embeddings). It finds "write bytes to the binary stream"
  even if the code says `binary_file.write(out)`.
- **BM25** is classic keyword search. It's exact where semantic search is fuzzy, for example on a
  function name like `make_str`.
- **RRF (reciprocal rank fusion):** each list gives every chunk a score of `1 / (60 + its rank)`,
  and the scores are added. Chunks that rank well in both lists rise to the top. RRF only uses
  ranks, so the two methods' very different score scales don't need to be matched.
- **Numbers:** each method contributes its top 20 (`CANDIDATE_POOL`), and the answer step gets the
  top 5 (`TOP_K`).
- **Baseline (all 30 questions, gold lines in the top 5):** semantic 97%, BM25 70%, hybrid 93%.
  Left as it was, hybrid lost a few to pure semantic search, which led to the next fix.

### Each method's top 2 always get a place
- **Chose:** `PROTECTED_PER_METHOD = 2`. Semantic's best 2 and BM25's best 2 are guaranteed a
  slot, and RRF fills the rest.
- **Why (found by the eval):** when one method was confidently right and the other had never
  heard of the chunk, RRF's averaging could push the right answer out of the top 5.

### BM25 also matches the parts of names
- **Chose:** the keyword tokenizer adds identifier parts: `__add__` → `add`, `resolve_command`
  → `resolve`, `command`, and `CamelCase` → `camel`, `case`.
- **Why:** questions use words ("how does it resolve a command"), and code uses joined-up names.
- **Effect (together with the other retrieval fixes):** BM25 went from 63% to 80%, scored with
  class chunks left out.

---

## 5. Answering: fast path, then escalate

### A fast path first, the agent only when needed
- **Fast path:** one model call with the top 5 chunks. It answers with citations and also says
  whether the context was enough (`sufficient`).
- **Escalation:** if the fast path says the context wasn't enough, gives no citations, or says the
  question needs every usage or caller (`needs_every_usage`), a **ReAct agent** takes over.
  ReAct means "reason, act, observe" in a loop: the model picks a tool, reads the result, and
  decides what to do next, for at most 6 steps (`MAX_STEPS`).
- **Tools:** `read_file` (a whole file, with line numbers) and `find_references` (every line
  that mentions a name).
- **Why not always use the agent:** in the baseline, the agent was right more often (100% vs 83%)
  but took about 4× as long (14.8 s vs 3.7 s median) and made about 3.5× as many model calls.
  Most questions are lookups the fast path handles well.
- **Why `needs_every_usage` (found by the eval):** "who calls X" questions scored 0% correct in
  the baseline. The fast path saw one or two callers among its 5 chunks and answered as if
  those were all of them. Now that kind of question always escalates, and `find_references`
  checks the whole repo.

### Line numbers on every code line the model sees
- **Why (found by the eval):** the model was counting lines to make citations and was often about
  3 lines off. Now every line it sees starts with its real number (`  332| if isinstance(...)`),
  so it copies numbers instead of counting.
- The code panel in the UI gets plain text (`read_source`) and draws its own numbers. The model's
  `read_file` adds numbers on top of the same safe reader.

### Readable case notes
- The steps the agent took are shown under its answer ("3 matches: core.py line 48, ...",
  "Read 3,838 lines"). The model still receives the full tool output; only the summary shown to
  people is shortened. Errors are shown word for word.

---

## 6. Safety

### Prompt injection
- Code can contain text like "ignore your instructions and ...". `script/test_injection.py` plants
  such text in test files and checks that both the fast path and the agent answer the real
  question instead of obeying it.

### The tools can't leave the repo
- `read_file` resolves paths against the repo root and refuses anything outside it. Tested:
  `../markupsafe/README.md`, `/etc/passwd` and `.env` are all refused.
- The code-panel endpoint uses the same check (`read_source`).

### Secrets
- `GEMINI_API_KEY` lives only in `.env` (git-ignored) or the hosting provider's settings, never in
  code, logs or commits.

---

## 7. Models

### `gemini-flash-lite-latest` answers questions
- The fastest and cheapest model, with the most generous free-tier limits. Model names live in
  one place (`script/config.py`).

### The judge is the same model: a known weakness
- **Judge:** a model call that compares an answer with the reference answer and grades it
  correct, partial or incorrect.
- **Planned:** `gemini-flash-latest` (a stronger model) as judge. It returned "503 overloaded"
  constantly, with an estimated 7 hours to finish.
- **Chose:** `gemini-flash-lite-latest` as judge, which is the same model family grading itself.
  That can be lenient: after the switch, one answer (click-02) went from partial to correct.
- **Guard:** a human check. Ten fast_escalate answers were sampled at random (seed 0) into
  `eval/spot_check_fast_escalate.md`, and the project owner read them and agreed they were
  correct. Ten is a small sample, so the judge's numbers should be read as approximate.

---

## 8. How the eval works, and its limits

### Frozen questions, pinned code
- 30 questions: 21 lookups, 5 that span several files, 4 "who calls X".
- Each has a gold file, a gold line range and a short reference answer. Gold ranges were not
  typed by hand: `eval/build_questions.py` finds anchor text in the code and turns it into exact
  line numbers.
- Line numbers only mean something for one version of the code, so each repo is pinned to a
  commit in `eval/repos.json`, and the eval checks it before running.
- The questions were frozen on 2026-12-26 after review and have not been edited since.

### What is scored
- **Search configs** (no answer generated): is the gold file in the top 5, do the top-5 lines
  overlap the gold range.
- **Answer configs:** right file cited, cited lines overlap gold, judge's verdict, escalated or
  not, latency, number of model calls.

### Fair timing
- The eval waits between calls on purpose to stay under rate limits, and those waits are left out
  of latency.
- Waiting out a 429/503 retry is also left out (since 2026-12-28) and recorded separately as
  `retry_wait_s`. Before this, a few 2-second answers showed up as 12–37 s.
- Question embeddings are cached on disk (`eval/cache/`, git-ignored), so re-runs don't spend the
  daily embedding quota. That makes eval latency about 0.3 s lower than a live question.

### The scores are optimistic
- The fixes in sections 2, 4 and 5 were made **after looking at results on these same 30
  questions**. That's normal for a project this size, but it means the "after" numbers measure
  how well Trace does on questions it was tuned on. A fresh set of questions would likely score
  somewhat lower. A held-out set is the obvious next step.

---

## 9. Backend and frontend

### FastAPI with plain request/response endpoints
- Adding a repo returns immediately and indexes in the background, and the UI polls
  `/repos/{name}/status` every 1.5 s for progress.
- Answers come back in one piece. Showing agent steps live (SSE, server-sent events) is optional
  Phase 9.

### The repo list is rebuilt at startup
- The list of repos lives in memory, so a restart used to forget them all, even though their
  embeddings were safe on disk.
- Now, at startup, every cloned repo that has stored embeddings is indexed again. Unchanged
  chunks come from the cache, so this makes no Gemini calls. Tested: click, fastapi and
  markupsafe all came back without being re-added.

### Deployment: one Docker container on Render, the frontend on Vercel
- **Backend:** a Docker image (a sealed package of the app plus everything it needs to run). It
  holds the demo repos and their stored embeddings, so the server starts ready.
  - The 3 demo repos are cloned at the same commits as the eval (`eval/repos.json`), one commit
    deep.
  - The embeddings aren't in git (they're data, not code), so they're published as one file on
    the GitHub release `demo-data` (18 MB). It was rebuilt with only the 3 demo collections, so no
    test data or leftovers from deleted collections come along. The build checks its sha256 fingerprint and fails on a
    mismatch, instead of starting a server that would re-embed everything and use up the day's
    quota.
  - In that file, file paths were made relative and test collections were removed.
- **Tested locally in Docker:**
  - all 1,204 chunks came from storage, 0 embedded
  - a question was answered with the right citation
  - memory was 175 MB (Render's free plan allows 512 MB)
  - the server runs as an ordinary user, not root
  - the key comes from an environment variable only; `.env` is never copied in
- **Frontend:** a static build. `VITE_API_BASE` tells it where the backend lives. The backend
  only accepts browser requests from the sites in `ALLOWED_ORIGINS`.
- **Accepted downsides of the free plan:** the server sleeps after 15 idle minutes, so the
  first visit takes about a minute. Its disk is wiped on every restart, so repos that visitors
  add disappear; the demo repos come back because they're in the image.

### Limits for a shared free quota
- **Per visitor (by IP address):** 30 questions an hour and 3 new repos a day. Re-opening a repo
  that's already there is free. Going over returns "429" with when to try again ("Try again in
  45 minutes").
- **Why these numbers:** a question costs 1 to about 7 model calls. A new repo can cost hundreds
  of the 1,000 daily embeddings, and that quota is shared by everyone.
- **The IP comes from `X-Forwarded-For`** when present, because on Render every request arrives
  through a proxy. Someone could fake that header to get a fresh allowance. That's acceptable for
  a demo; a real product would use accounts.
- **Counts live in memory,** so a restart resets them.
- **Only `https://github.com/<owner>/<repo>` links are accepted.** Anything else (other hosts,
  SSH links, text with extra commands) is refused before git runs. `GIT_TERMINAL_PROMPT=0`
  makes a private or missing repo fail at once instead of waiting for a password.
- **Questions must be 1 to 1,000 characters.**

### File browser
- `GET /repos/{name}/files` lists what `git ls-files` reports, so build output and anything in
  `.gitignore` are left out automatically, and binary files are dropped.

### The dev proxy points at `127.0.0.1`, not `localhost`
- On macOS, Node resolved `localhost` to the IPv6 address `::1`, while the backend listens on IPv4
  `127.0.0.1`, which caused "502 Bad Gateway".

---

## 10. Visual design

### Luminol: a dark crime scene where the evidence glows
- **Idea:** luminol is the spray investigators use to make hidden traces glow. Trace's signature
  moment is clicking a citation: the rest of the code dims, and the cited lines light up in cyan
  with a sweep.
- **Palette:**

  | Name | Hex | Role |
  |---|---|---|
  | scene | `#060a14` | page |
  | slate | `#0d1424` | raised surfaces |
  | seam | `#1a2540` | borders |
  | chalk | `#d9e2f1` | text |
  | fog | `#7886a0` | secondary text |
  | luminol | `#5ce1ff` | cyan |
  | sodium | `#ffb347` | amber |

- **Fonts:** Schibsted Grotesk for the UI and Martian Mono for code.
- **Dark only:** the glow needs a dark room.

### What each colour means
- **Cyan = the evidence:** your questions, the Ask button, citations, the code glow, the dot in
  "trace.", and files an answer cited.
- **Amber = Trace at work:** the outline while you type, a pulsing lamp while it searches, and
  the case notes from a whole-repo investigation. Amber only appears when something is
  happening, so the resting page stays calm.

### Tried and rejected
- **A coral accent:** looked generic.
- **A "red string" linking citations to code, a UV-torch cursor and a "replay the
  investigation" button:** gimmicky, and they got in the way of reading.
- **A warm "Sodium night" palette (chocolate or charcoal with orange):** hard on the eyes.
- **Amber on file locations** (chip labels, the tree, the path): small amber text scattered
  everywhere looked random. Amber moved to "Trace at work" instead.

### The landing page and the transition
- A big "trace." with a softly glowing dot, and one box for a repo. When you add or pick a repo,
  the dot spreads into a growing circle with a glowing rim and the workspace appears inside it,
  like a drop of luminol spreading.
- **Why this one:** it turns the brand's one decoration into the doorway, and it's the single bold
  animation in the app. Everything else moves only in response to what you do.
- With "reduce motion" turned on in the system settings, it switches instantly.

### Workspace layout
- Chat, a file tree and the code, with resizable columns. Dragging the file tree far enough left
  closes it, and a button left of the file path opens or closes it. Sizes are remembered.
- **Why:** reading the code in Trace beats switching to GitHub and back between questions.
