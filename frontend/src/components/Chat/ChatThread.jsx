import { useEffect, useRef } from "react";
import Turn from "./Turn";
import Composer from "./Composer";
import "./ChatThread.css";

export default function ChatThread({ turns, activeKey, onCitationClick, onAsk, repoName, disabled }) {
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
    }
  }, [turns.length]);

  return (
    <div className="chat-col">
      <div className="thread-scroll" ref={scrollRef}>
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
