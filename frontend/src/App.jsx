import { useEffect, useMemo, useRef, useState } from "react";
import Landing from "./components/Landing/Landing";
import TopBar from "./components/TopBar/TopBar";
import ChatThread from "./components/Chat/ChatThread";
import CodePanel from "./components/CodePanel/CodePanel";
import FileTree from "./components/Explorer/FileTree";
import Splitter from "./components/Splitter/Splitter";
import { citationKey } from "./components/Chat/citationKey";
import { listRepos, addRepo, askQuestion, getFile, listFiles } from "./api/client";
import { useRepoStatus } from "./hooks/useRepoStatus";
import "./App.css";

function fileContentToLines(content) {
  return content.split("\n").map((text, i) => [i + 1, text]);
}

// The backend may report a file as target_repos/<repo>/src/... ; show it from the repo root.
function repoRelative(path) {
  return path.replace(/^.*target_repos\/[^/]+\//, "");
}

function statusText(status) {
  if (!status) return "";
  if (status.status === "cloning") return "Cloning…";
  if (status.status === "error") return `Indexing failed: ${status.error}`;
  if (status.status === "indexing") {
    return `Indexing ${status.files_done} of ${status.files_total} files…`;
  }
  const skipped = status.skipped?.length ? `, ${status.skipped.length} left out` : "";
  return `${status.chunks_embedded + status.chunks_cached} chunks from ${status.files_total} files${skipped}`;
}

// Column sizes, remembered between visits.
const CHAT_MIN = 300;
const CODE_MIN = 360;
const TREE_MIN = 170;
const TREE_MAX = 480;
const TREE_DEFAULT = 240;
const TREE_SNAP_CLOSED = 110; // drag the file list narrower than this and it closes

function stored(key, fallback) {
  const raw = localStorage.getItem(key);
  return raw === null ? fallback : JSON.parse(raw);
}

const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function App() {
  // "landing" → "revealing" (the workspace grows out of the dot) → "workspace"
  const [view, setView] = useState("landing");
  const [origin, setOrigin] = useState({ x: 0, y: 0, r: 0 });

  const [repos, setRepos] = useState([]);
  const [repoError, setRepoError] = useState(null);
  const [selectedRepo, setSelectedRepo] = useState(null);
  const [chatsByRepo, setChatsByRepo] = useState({});
  const [files, setFiles] = useState(null);
  const [filesError, setFilesError] = useState(null);
  const [currentFile, setCurrentFile] = useState(null);
  const [highlightRange, setHighlightRange] = useState(null);
  const [activeKey, setActiveKey] = useState(null);
  const [glowId, setGlowId] = useState(0);
  const [fileError, setFileError] = useState(null);

  const [chatWidth, setChatWidth] = useState(() => stored("trace.chatWidth", null)); // null = 40% default
  const [treeWidth, setTreeWidth] = useState(() => stored("trace.treeWidth", TREE_DEFAULT));
  const [isTreeOpen, setIsTreeOpen] = useState(() => stored("trace.treeOpen", true));
  const bodyRef = useRef(null);
  const explorerRef = useRef(null);
  const treeWidthBeforeDrag = useRef(TREE_DEFAULT);

  useEffect(() => {
    localStorage.setItem("trace.chatWidth", JSON.stringify(chatWidth));
    localStorage.setItem("trace.treeWidth", JSON.stringify(treeWidth));
    localStorage.setItem("trace.treeOpen", JSON.stringify(isTreeOpen));
  }, [chatWidth, treeWidth, isTreeOpen]);

  function resizeChat(x) {
    const body = bodyRef.current.getBoundingClientRect();
    setChatWidth(clamp(x - body.left, CHAT_MIN, body.width - CODE_MIN));
  }

  // Dragging the file list past the snap point closes it; dragging back out reopens it.
  function resizeTree(x) {
    const explorer = explorerRef.current.getBoundingClientRect();
    const width = x - explorer.left;
    if (width < TREE_SNAP_CLOSED) {
      setIsTreeOpen(false);
      // reopening brings back the width it had before this drag, not the squeezed one
      setTreeWidth(treeWidthBeforeDrag.current);
    } else {
      setIsTreeOpen(true);
      // never so wide that the code itself gets squeezed out
      setTreeWidth(clamp(width, TREE_MIN, Math.min(TREE_MAX, explorer.width - 280)));
    }
  }

  function currentChatWidth() {
    return chatWidth ?? bodyRef.current.querySelector(".chat-col").getBoundingClientRect().width;
  }

  const status = useRepoStatus(selectedRepo);
  const turns = useMemo(() => chatsByRepo[selectedRepo] || [], [chatsByRepo, selectedRepo]);
  // The status hook can still hold the previous repo's status for a moment after a switch.
  const isReady = status?.status === "done" && status.repo_name === selectedRepo;

  // Files any answer in this conversation cited get a luminol speck in the tree.
  const citedPaths = useMemo(
    () => new Set(turns.flatMap((t) => (t.citations || []).map((c) => repoRelative(c.file)))),
    [turns]
  );

  async function refreshRepos() {
    try {
      setRepos(await listRepos());
      setRepoError(null);
    } catch (e) {
      setRepoError(`Couldn't reach the Trace server: ${e.message}`);
    }
  }

  useEffect(() => {
    refreshRepos();
  }, []);

  // The file list arrives once the repo is indexed.
  useEffect(() => {
    if (!selectedRepo || !isReady) return;
    let cancelled = false;
    listFiles(selectedRepo)
      .then((data) => !cancelled && setFiles(data.files))
      .catch((e) => !cancelled && setFilesError(`Couldn't list files: ${e.message}`));
    return () => {
      cancelled = true;
    };
  }, [selectedRepo, isReady]);

  function selectRepo(repoName) {
    if (repoName === selectedRepo) return; // same repo: keep its files, open file and conversation
    setSelectedRepo(repoName);
    setFiles(null);
    setFilesError(null);
    setCurrentFile(null);
    setHighlightRange(null);
    setActiveKey(null);
    setFileError(null);
  }

  function enterWorkspace(repoName, dot) {
    selectRepo(repoName);
    if (prefersReducedMotion()) {
      setView("workspace");
      return;
    }
    // radius that reaches the farthest corner of the window from the dot
    const r = Math.hypot(Math.max(dot.x, window.innerWidth - dot.x), Math.max(dot.y, window.innerHeight - dot.y));
    setOrigin({ x: dot.x, y: dot.y, r });
    setView("revealing");
  }

  async function handleAddFromLanding(repoUrl, dot) {
    const { repo_name } = await addRepo(repoUrl);
    await refreshRepos();
    enterWorkspace(repo_name, dot);
  }

  async function handleAddFromTopBar(repoUrl) {
    const { repo_name } = await addRepo(repoUrl);
    await refreshRepos();
    selectRepo(repo_name);
  }

  function goHome() {
    refreshRepos();
    setView("landing");
  }

  async function openFile(path, range = null) {
    setFileError(null);
    try {
      const file = await getFile(selectedRepo, path);
      setCurrentFile({ path: repoRelative(file.path), lines: fileContentToLines(file.content) });
      setHighlightRange(range);
      setGlowId((n) => n + 1); // a fresh view: replays the glow, or starts a new file at the top
      return true;
    } catch (e) {
      // Shown on screen, not hidden in the console: a file we can't open is a real problem.
      setFileError(`Couldn't open ${repoRelative(path)}: ${e.message}`);
      return false;
    }
  }

  async function handleCitationClick(citation) {
    if (await openFile(citation.file, [citation.lineno, citation.end_lineno])) {
      setActiveKey(citationKey(citation));
    }
  }

  async function handleTreeOpen(path) {
    if (await openFile(path)) setActiveKey(null);
  }

  function handleLightsOn() {
    setHighlightRange(null);
    setActiveKey(null);
  }

  function updateTurn(repoName, index, patch) {
    setChatsByRepo((prev) => {
      const next = [...(prev[repoName] || [])];
      next[index] = { ...next[index], ...patch };
      return { ...prev, [repoName]: next };
    });
  }

  async function handleAsk(question) {
    const repoName = selectedRepo;
    const placeholder = { question, answer: "", citations: [], path: "fast", case_notes: [], loading: true };

    setChatsByRepo((prev) => ({ ...prev, [repoName]: [...(prev[repoName] || []), placeholder] }));
    const index = (chatsByRepo[repoName] || []).length;

    const startedAt = performance.now();
    try {
      const result = await askQuestion(repoName, question);
      const seconds = (performance.now() - startedAt) / 1000;
      updateTurn(repoName, index, { ...result, seconds, loading: false });
    } catch (e) {
      updateTurn(repoName, index, { error: `The question couldn't be answered: ${e.message}`, loading: false });
    }
  }

  const treeToggle = (
    <button
      className="tree-toggle"
      aria-label={isTreeOpen ? "Hide the file list" : "Show the file list"}
      aria-expanded={isTreeOpen}
      title={isTreeOpen ? "Hide files" : "Show files"}
      onClick={() => setIsTreeOpen((open) => !open)}
    >
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <rect x="1.75" y="2.75" width="12.5" height="10.5" rx="2" stroke="currentColor" strokeWidth="1.3" />
        <path d="M6 3v10" stroke="currentColor" strokeWidth="1.3" />
        {isTreeOpen && <rect x="2.6" y="3.6" width="2.6" height="8.8" rx="0.8" fill="currentColor" opacity="0.55" />}
      </svg>
    </button>
  );

  const showLanding = view !== "workspace";
  const showWorkspace = view !== "landing";

  return (
    <div className="app">
      {showLanding && (
        <Landing
          repos={repos}
          error={repoError}
          onAdd={handleAddFromLanding}
          onOpen={enterWorkspace}
          isLeaving={view === "revealing"}
        />
      )}

      {showWorkspace && (
        <div
          className={`workspace ${view === "revealing" ? "is-revealing" : ""}`}
          style={{ "--ox": `${origin.x}px`, "--oy": `${origin.y}px`, "--or": `${origin.r}px` }}
          onAnimationEnd={(e) => e.target === e.currentTarget && setView("workspace")}
        >
          <TopBar
            repos={repos}
            selectedRepo={selectedRepo}
            onSelectRepo={selectRepo}
            onAddRepo={handleAddFromTopBar}
            onHome={goHome}
            statusText={statusText(status)}
          />
          <div className="body" ref={bodyRef}>
            <ChatThread
              style={chatWidth ? { flex: `0 0 ${chatWidth}px` } : undefined}
              turns={turns}
              activeKey={activeKey}
              onCitationClick={handleCitationClick}
              onAsk={handleAsk}
              repoName={selectedRepo}
              disabled={!isReady}
            />
            <Splitter
              label="Resize the conversation"
              onDrag={resizeChat}
              onNudge={(dx) => resizeChat(bodyRef.current.getBoundingClientRect().left + currentChatWidth() + dx)}
              onReset={() => setChatWidth(null)}
            />
            <section className={`explorer ${currentFile ? "has-file" : ""}`} aria-label="Code" ref={explorerRef}>
              {!isTreeOpen ? null : files ? (
                <FileTree
                  key={selectedRepo}
                  width={treeWidth}
                  repoName={selectedRepo}
                  files={files}
                  error={filesError}
                  currentPath={currentFile?.path}
                  citedPaths={citedPaths}
                  onOpenFile={handleTreeOpen}
                />
              ) : (
                <div className="tree tree-waiting" style={{ width: treeWidth }}>{filesError || (isReady ? "Loading files…" : "Files appear once indexing finishes.")}</div>
              )}
              <Splitter
                label="Resize the file list"
                onDragStart={() => {
                  if (isTreeOpen) treeWidthBeforeDrag.current = treeWidth;
                }}
                onDrag={resizeTree}
                onNudge={(dx) => {
                  if (!isTreeOpen) return dx > 0 && setIsTreeOpen(true);
                  resizeTree(explorerRef.current.getBoundingClientRect().left + treeWidth + dx);
                }}
                onReset={() => {
                  setIsTreeOpen(true);
                  setTreeWidth(TREE_DEFAULT);
                }}
              />
              {currentFile ? (
                <CodePanel
                  treeToggle={treeToggle}
                  file={currentFile}
                  highlightRange={highlightRange}
                  glowId={glowId}
                  onClose={() => {
                    setCurrentFile(null);
                    setActiveKey(null);
                  }}
                  onLightsOn={handleLightsOn}
                />
              ) : (
                <div className="code-placeholder">
                  <div className="placeholder-head">{treeToggle}</div>
                  <p>Pick a file on the left, or click a citation to see the lines it points to.</p>
                </div>
              )}
              {fileError && <div className="file-error">{fileError}</div>}
            </section>
          </div>
        </div>
      )}
      {view === "revealing" && (
        <div
          className="reveal-ring"
          aria-hidden="true"
          style={{ "--ox": `${origin.x}px`, "--oy": `${origin.y}px`, "--or": `${origin.r}px` }}
        />
      )}
    </div>
  );
}
