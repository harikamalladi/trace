import { useState } from "react";
import TopBar from "./components/TopBar/TopBar";
import ChatThread from "./components/Chat/ChatThread";
import CodePanel from "./components/CodePanel/CodePanel";
import { mockRepos, mockTurns, mockFile } from "./mock/mockData";
import "./App.css";

export default function App() {
  const [repos] = useState(mockRepos);
  const [selectedRepo, setSelectedRepo] = useState(mockRepos[0].repo_name);
  const [turns, setTurns] = useState(mockTurns);
  const [isCodePanelOpen, setIsCodePanelOpen] = useState(true);
  const [highlightRange, setHighlightRange] = useState([
    mockTurns[0].citations[0].lineno,
    mockTurns[0].citations[0].end_lineno,
  ]);

  function handleCitationClick(citation) {
    setHighlightRange([citation.lineno, citation.end_lineno]);
    setIsCodePanelOpen(true);
  }

  function handleAsk(question) {
    // Phase 16: visual-only — no backend wired up yet (that's Phase 17),
    // so a new question is just added to the thread with no answer yet.
    setTurns((prev) => [...prev, { question, answer: "", citations: [], path: "fast", case_notes: [] }]);
  }

  return (
    <div className="app">
      <TopBar
        repos={repos}
        selectedRepo={selectedRepo}
        onSelectRepo={setSelectedRepo}
        statusText="189 chunks indexed · 2 files · hybrid retrieval"
      />
      <div className="body">
        <ChatThread turns={turns} onCitationClick={handleCitationClick} onAsk={handleAsk} repoName={selectedRepo} />
        <CodePanel
          file={mockFile}
          highlightRange={highlightRange}
          isOpen={isCodePanelOpen}
          onClose={() => setIsCodePanelOpen(false)}
          onReopen={() => setIsCodePanelOpen(true)}
        />
      </div>
    </div>
  );
}
