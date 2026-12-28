import { useRef, useState } from "react";
import "./Landing.css";

// The front door: a big wordmark, one box for a repo URL, and the repos
// that are already indexed. Entering hands the dot's position to App,
// which grows the workspace out of it.
export default function Landing({ repos, error: serverError, onAdd, onOpen, isLeaving }) {
  const [url, setUrl] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const dotRef = useRef(null);

  function dotCenter() {
    const r = dotRef.current.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) return;
    setIsSubmitting(true);
    setError(null);
    try {
      await onAdd(trimmed, dotCenter());
    } catch (err) {
      setError(err.message);
      setIsSubmitting(false);
    }
  }

  return (
    <main className={`landing ${isLeaving ? "is-leaving" : ""}`}>
      <div className="landing-inner">
        <h1 className="landing-mark">
          trace
          <span className="landing-dot" ref={dotRef} aria-hidden="true" />
        </h1>
        <p className="landing-pitch">
          Point it at a Python repo on GitHub and ask anything.
          <br />
          Every answer lights up the exact lines it came from.
        </p>

        <form className="landing-form" onSubmit={handleSubmit}>
          <input
            type="text"
            aria-label="GitHub repo URL"
            placeholder="https://github.com/owner/repo"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            disabled={isSubmitting}
            autoFocus
          />
          <button type="submit" disabled={isSubmitting || !url.trim()}>
            {isSubmitting ? "Opening…" : "Investigate"}
          </button>
        </form>
        {(error || serverError) && <p className="landing-error">{error || serverError}</p>}

        {repos.length > 0 && (
          <div className="landing-recent">
            <span>Already indexed</span>
            {repos.map((r) => (
              <button key={r.repo_name} onClick={() => onOpen(r.repo_name, dotCenter())}>
                {r.repo_name}
              </button>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
