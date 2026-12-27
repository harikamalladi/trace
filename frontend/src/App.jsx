import { useEffect, useState } from "react";
import TopBar from "./components/TopBar/TopBar";
import ChatThread from "./components/Chat/ChatThread";
import CodePanel from "./components/CodePanel/CodePanel";
import { citationKey } from "./components/Chat/citationKey";
import { listRepos, addRepo, askQuestion, getFile } from "./api/client";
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

export default function App() {
  const [repos, setRepos] = useState([]);
  const [selectedRepo, setSelectedRepo] = useState(null);
  const [chatsByRepo, setChatsByRepo] = useState({});
  const [isCodePanelOpen, setIsCodePanelOpen] = useState(false);
  const [currentFile, setCurrentFile] = useState(null);
  const [highlightRange, setHighlightRange] = useState(null);
  const [activeKey, setActiveKey] = useState(null);
  const [glowId, setGlowId] = useState(0);
  const [fileError, setFileError] = useState(null);

  const status = useRepoStatus(selectedRepo);
  const turns = chatsByRepo[selectedRepo] || [];
  const isReady = status?.status === "done";

  useEffect(() => {
    refreshRepos();
  }, []);

  async function refreshRepos() {
    const data = await listRepos();
    setRepos(data);
    if (!selectedRepo && data.length > 0) {
      setSelectedRepo(data[0].repo_name);
    }
  }

  async function handleAddRepo(repoUrl) {
    const { repo_name } = await addRepo(repoUrl);
    await refreshRepos();
    setSelectedRepo(repo_name);
  }

  async function handleCitationClick(citation) {
    setFileError(null);
    try {
      const file = await getFile(selectedRepo, citation.file);
      setCurrentFile({ path: repoRelative(file.path), lines: fileContentToLines(file.content) });
      setHighlightRange([citation.lineno, citation.end_lineno]);
      setActiveKey(citationKey(citation));
      setGlowId((n) => n + 1); // replays the glow even when the same citation is clicked twice
      setIsCodePanelOpen(true);
    } catch (e) {
      // Shown on screen, not hidden in the console: a citation we can't open is a real problem.
      setFileError(`Couldn't open ${repoRelative(citation.file)}: ${e.message}`);
    }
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

  return (
    <div className="app">
      <TopBar
        repos={repos}
        selectedRepo={selectedRepo}
        onSelectRepo={setSelectedRepo}
        onAddRepo={handleAddRepo}
        statusText={statusText(status)}
      />
      <div className="body">
        {selectedRepo ? (
          <ChatThread
            turns={turns}
            activeKey={activeKey}
            onCitationClick={handleCitationClick}
            onAsk={handleAsk}
            repoName={selectedRepo}
            disabled={!isReady}
          />
        ) : (
          <div className="empty-state">Add a GitHub repo above to start asking questions about it.</div>
        )}
        {currentFile && (
          <CodePanel
            file={currentFile}
            highlightRange={highlightRange}
            glowId={glowId}
            isOpen={isCodePanelOpen}
            onClose={() => setIsCodePanelOpen(false)}
            onReopen={() => setIsCodePanelOpen(true)}
            onLightsOn={handleLightsOn}
          />
        )}
        {!currentFile && selectedRepo && (
          <section className="code-placeholder" aria-label="Source code">
            {fileError || "Click a citation to see the code it points to."}
          </section>
        )}
        {currentFile && fileError && <div className="file-error">{fileError}</div>}
      </div>
    </div>
  );
}
