import { useEffect, useRef } from "react";
import "./CodePanel.css";

export default function CodePanel({ file, highlightRange, isOpen, onClose, onReopen }) {
  const highlightedRef = useRef(null);

  useEffect(() => {
    if (isOpen && highlightedRef.current) {
      highlightedRef.current.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [isOpen, highlightRange]);

  if (!isOpen) {
    return (
      <button className="code-toggle-floating" onClick={onReopen}>
        <svg width="12" height="12" viewBox="0 0 16 16" fill="none">
          <path
            d="M5 4L2 8l3 4M11 4l3 4-3 4"
            stroke="currentColor"
            strokeWidth="1.3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        Code
      </button>
    );
  }

  const [start, end] = highlightRange || [];

  return (
    <div className="code-panel">
      <div className="code-header">
        <div className="code-path">
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none">
            <path
              d="M9.5 2H4.5A1.5 1.5 0 0 0 3 3.5v9A1.5 1.5 0 0 0 4.5 14h7a1.5 1.5 0 0 0 1.5-1.5V5.5L9.5 2Z"
              stroke="currentColor"
              strokeWidth="1.1"
            />
            <path d="M9 2v3.5h3.5" stroke="currentColor" strokeWidth="1.1" />
          </svg>
          {file.path}
        </div>
        <button className="code-close" aria-label="Close code panel" onClick={onClose}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      <div className="code-body">
        <pre className="code">
          {file.lines.map(([lineNo, text]) => {
            const isHighlighted = start != null && lineNo >= start && lineNo <= end;
            return (
              <div
                key={lineNo}
                ref={isHighlighted && lineNo === start ? highlightedRef : null}
                className={`code-line ${isHighlighted ? "highlighted" : ""}`}
              >
                <span className="ln">{lineNo}</span>
                <span>{text}</span>
              </div>
            );
          })}
        </pre>
      </div>
    </div>
  );
}
