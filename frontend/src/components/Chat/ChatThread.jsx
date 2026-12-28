import { useEffect, useRef } from "react";
import { displayName } from "../../repoName";
import Turn from "./Turn";
import Composer from "./Composer";
import "./ChatThread.css";

// Questions that make sense for any Python repo, for an empty conversation.
const STARTERS = [
  "What does this project do, and where is its main entry point?",
  "What are the most important classes, and how do they fit together?",
  "How does it handle errors?",
];

export default function ChatThread({ turns, activeKey, onCitationClick, onAsk, repoName, disabled, style }) {
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [turns.length]);

  return (
    <div className="chat-col" style={style}>
      <div className="thread-scroll" ref={scrollRef}>
        {turns.length === 0 && (
          <div className="thread-empty">
            <h2>What do you want to know about {displayName(repoName)}?</h2>
            <p>Trace reads the code to answer, then shows you the lines it used.</p>
            <ul>
              {STARTERS.map((q) => (
                <li key={q}>
                  <button disabled={disabled} onClick={() => onAsk(q)}>
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="thread">
          {turns.map((turn, i) => (
            <Turn key={i} turn={turn} activeKey={activeKey} onCitationClick={onCitationClick} />
          ))}
        </div>
      </div>
      <Composer onSubmit={onAsk} repoName={repoName} disabled={disabled} />
    </div>
  );
}
