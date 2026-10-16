import RepoSwitcher from "./RepoSwitcher";
import "./TopBar.css";

export default function TopBar({ repos, selectedRepo, onSelectRepo, onAddRepo, statusText }) {
  return (
    <div className="topbar">
      <div className="wordmark-block">
        <div className="wordmark">
          <svg className="mark" width="18" height="18" viewBox="0 0 18 18" fill="none">
            <path
              d="M2 14L7 6L11 10L16 3"
              stroke="currentColor"
              strokeWidth="1.4"
              strokeDasharray="2.5 2.5"
              strokeLinecap="round"
            />
            <circle cx="2" cy="14" r="1.6" fill="currentColor" />
            <circle cx="7" cy="6" r="1.6" fill="currentColor" />
            <circle cx="11" cy="10" r="1.6" fill="currentColor" />
            <circle cx="16" cy="3" r="1.6" fill="currentColor" />
          </svg>
          <span className="name">Trace</span>
        </div>
        <div className="index-status">
          <span className="dot" />
          {statusText}
        </div>
      </div>
      <RepoSwitcher repos={repos} selectedRepo={selectedRepo} onSelectRepo={onSelectRepo} onAddRepo={onAddRepo} />
    </div>
  );
}
