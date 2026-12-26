import { useEffect, useState } from "react";
import TopBar from "./components/TopBar/TopBar";
import ChatThread from "./components/Chat/ChatThread";
import CodePanel from "./components/CodePanel/CodePanel";
import { listRepos, addRepo, askQuestion, getFile } from "./api/client";
import { useRepoStatus } from "./hooks/useRepoStatus";
import "./App.css";

function fileContentToLines(content) {
  return content.split("\n").map((text, i) => [i + 1, text]);
}

function statusText(status) {
  if (!status) return "no repo selected";
  if (status.status === "cloning") return "cloning…";
  if (status.status === "error") return `indexing failed: ${status.error}`;
  if (status.status === "indexing") {
    return `indexing… ${status.files_done}/${status.files_total} files`;
  }
  const skipped = status.skipped?.length ? ` · ${status.skipped.length} files not indexed` : "";
  return `${status.chunks_embedded + status.chunks_cached} chunks indexed · ${status.files_total} files${skipped}`;
}

export default function App() {
  const [repos, setRepos] = useState([]);
  const [selectedRepo, setSelectedRepo] = useState(null);
  const [chatsByRepo, setChatsByRepo] = useState({});
  const [isCodePanelOpen, setIsCodePanelOpen] = useState(false);
  const [currentFile, setCurrentFile] = useState(null);
  const [highlightRange, setHighlightRange] = useState(null);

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
    try {
      const file = await getFile(selectedRepo, citation.file);
      setCurrentFile({ path: file.path, lines: fileContentToLines(file.content) });
      setHighlightRange([citation.lineno, citation.end_lineno]);
      setIsCodePanelOpen(true);
    } catch (e) {
      console.error("Could not load file for citation:", e);
    }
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

    try {
      const result = await askQuestion(repoName, question);
      updateTurn(repoName, index, { ...result, loading: false });
    } catch (e) {
      updateTurn(repoName, index, { answer: `Something went wrong: ${e.message}`, loading: false });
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
            isOpen={isCodePanelOpen}
            onClose={() => setIsCodePanelOpen(false)}
            onReopen={() => setIsCodePanelOpen(true)}
          />
        )}
      </div>
    </div>
  );
}
