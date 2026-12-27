import { useEffect, useRef } from "react";
import { tokenizeLine } from "./highlight";
import "./CodePanel.css";

function CodeText({ text }) {
  if (!text) return " ";
  return tokenizeLine(text).map((t, i) =>
    t.kind ? (
      <span key={i} className={t.kind}>
        {t.text}
      </span>
    ) : (
      t.text
    )
  );
}

export default function CodePanel({ file, highlightRange, glowId, isOpen, onClose, onReopen, onLightsOn }) {
  const bodyRef = useRef(null);
  const firstLitRef = useRef(null);

  // Bring the cited lines into view, a third of the way down the panel.
  useEffect(() => {
    const body = bodyRef.current;
    const first = firstLitRef.current;
    if (!isOpen || !body || !first) return;
    const top = first.offsetTop - body.clientHeight / 3;
    // Glide only over short distances: a smooth scroll across thousands of
    // lines takes seconds, so far-away lines are jumped to and the glow does the work.
    const isNear = Math.abs(top - body.scrollTop) < body.clientHeight * 2;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    body.scrollTo({ top, behavior: isNear && !reduce ? "smooth" : "auto" });
  }, [isOpen, glowId]);

  if (!isOpen) {
    return (
      <button className="code-toggle-floating" onClick={onReopen}>
        Show code
      </button>
    );
  }

  const [start, end] = highlightRange || [];
  const isDark = start != null;
  const rangeText = !isDark ? "" : start === end ? `line ${start}` : `lines ${start}–${end}`;

  return (
    <section className={`code-panel ${isDark ? "is-dark" : ""}`} aria-label="Source code">
      <div className="code-header">
        <span className="code-path">{file.path}</span>
        <span className="code-range">{rangeText}</span>
        {isDark && (
          <button className="lights" onClick={onLightsOn}>
            Lights on
          </button>
        )}
        <button className="code-close" aria-label="Close code panel" onClick={onClose}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      {/* keyed by glowId so the glow animation replays on every citation click */}
      <div className="code-body" ref={bodyRef} key={glowId}>
        {file.lines.map(([lineNo, text]) => {
          const lit = isDark && lineNo >= start && lineNo <= end;
          return (
            <div
              key={lineNo}
              ref={lit && lineNo === start ? firstLitRef : null}
              className={`line ${lit ? "lit" : ""}`}
              style={lit ? { "--delay": `${Math.min(lineNo - start, 12) * 45}ms` } : undefined}
            >
              <span className="ln">{lineNo}</span>
              <span className="src">
                <CodeText text={text} />
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
