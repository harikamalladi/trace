import RepoSwitcher from "./RepoSwitcher";
import "./TopBar.css";

export default function TopBar({ repos, selectedRepo, onSelectRepo, onAddRepo, statusText }) {
  return (
    <header className="topbar">
      <div className="wordmark">trace</div>
      <RepoSwitcher repos={repos} selectedRepo={selectedRepo} onSelectRepo={onSelectRepo} onAddRepo={onAddRepo} />
      <div className="index-status">{statusText}</div>
    </header>
  );
}
