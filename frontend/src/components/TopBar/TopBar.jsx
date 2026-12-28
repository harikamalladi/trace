import RepoSwitcher from "./RepoSwitcher";
import "./TopBar.css";

export default function TopBar({ repos, selectedRepo, onSelectRepo, onAddRepo, onHome, statusText }) {
  return (
    <header className="topbar">
      <button className="wordmark" onClick={onHome} aria-label="Back to the start page">
        trace
      </button>
      <RepoSwitcher repos={repos} selectedRepo={selectedRepo} onSelectRepo={onSelectRepo} onAddRepo={onAddRepo} />
      <div className="index-status">{statusText}</div>
    </header>
  );
}
