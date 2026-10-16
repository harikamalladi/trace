import { useEffect, useRef, useState } from "react";
import "./RepoSwitcher.css";

export default function RepoSwitcher({ repos, selectedRepo, onSelectRepo, onAddRepo }) {
  const [open, setOpen] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [url, setUrl] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const ref = useRef(null);

  useEffect(() => {
    function handleClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) {
        setOpen(false);
        setShowAddForm(false);
        setError(null);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  async function handleAddSubmit(e) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) return;

    setIsSubmitting(true);
    setError(null);
    try {
      await onAddRepo(trimmed);
      setUrl("");
      setShowAddForm(false);
      setOpen(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="repo-switcher" ref={ref}>
      <button className="repo-button" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen((o) => !o)}>
        <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
          <path
            d="M2 3.5C2 2.67 2.67 2 3.5 2H8l1.5 1.5H12.5C13.33 3.5 14 4.17 14 5v7.5c0 .83-.67 1.5-1.5 1.5h-9A1.5 1.5 0 0 1 2 12.5v-9Z"
            stroke="currentColor"
            strokeWidth="1.1"
          />
        </svg>
        {selectedRepo || "add a repo"}
        <svg className={`chev ${open ? "chev-open" : ""}`} width="10" height="10" viewBox="0 0 16 16" fill="none">
          <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      </button>
      {open && (
        <div className="repo-menu">
          {repos.map((r) => (
            <button
              key={r.repo_name}
              className={r.repo_name === selectedRepo ? "active" : ""}
              onClick={() => {
                onSelectRepo(r.repo_name);
                setOpen(false);
              }}
            >
              {r.repo_name}
            </button>
          ))}

          {showAddForm ? (
            <form className="repo-add-form" onSubmit={handleAddSubmit}>
              <input
                type="text"
                autoFocus
                placeholder="https://github.com/owner/repo.git"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                disabled={isSubmitting}
              />
              {error && <div className="repo-add-error">{error}</div>}
              <button type="submit" disabled={isSubmitting}>
                {isSubmitting ? "Adding…" : "Add"}
              </button>
            </form>
          ) : (
            <button className="repo-add-trigger" onClick={() => setShowAddForm(true)}>
              + Add repo
            </button>
          )}
        </div>
      )}
    </div>
  );
}
