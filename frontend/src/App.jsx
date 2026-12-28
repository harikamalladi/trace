import { useEffect, useMemo, useState } from "react";
import Landing from "./components/Landing/Landing";
import TopBar from "./components/TopBar/TopBar";
import ChatThread from "./components/Chat/ChatThread";
import CodePanel from "./components/CodePanel/CodePanel";
import FileTree from "./components/Explorer/FileTree";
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
          <div className="body">
            <ChatThread
              turns={turns}
              activeKey={activeKey}
              onCitationClick={handleCitationClick}
              onAsk={handleAsk}
              repoName={selectedRepo}
              disabled={!isReady}
            />
            <section className={`explorer ${currentFile ? "has-file" : ""}`} aria-label="Code">
              {files ? (
                <FileTree
                  key={selectedRepo}
                  repoName={selectedRepo}
                  files={files}
                  error={filesError}
                  currentPath={currentFile?.path}
                  citedPaths={citedPaths}
                  onOpenFile={handleTreeOpen}
                />
              ) : (
                <div className="tree tree-waiting">{filesError || (isReady ? "Loading files…" : "Files appear once indexing finishes.")}</div>
              )}
              {currentFile ? (
                <CodePanel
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
                <div className="code-placeholder">Pick a file on the left, or click a citation to see the lines it points to.</div>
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
