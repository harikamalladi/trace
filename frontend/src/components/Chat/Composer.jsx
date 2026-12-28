import { useRef, useState } from "react";
import { displayName } from "../../repoName";
import "./Composer.css";

export default function Composer({ onSubmit, repoName, disabled }) {
  const [value, setValue] = useState("");
  const textareaRef = useRef(null);

  function autoGrow() {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 140) + "px";
  }

  function handleSubmit() {
    if (disabled) return;
    const text = value.trim();
    if (!text) return;
    onSubmit(text);
    setValue("");
    requestAnimationFrame(autoGrow);
  }

  return (
    <div className="composer">
      <div className="composer-inner">
        <textarea
          ref={textareaRef}
          aria-label="Your question"
          rows={1}
          disabled={disabled}
          placeholder={disabled ? "Waiting for indexing to finish…" : `Ask about ${displayName(repoName)}`}
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            autoGrow();
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit();
            }
          }}
        />
        <button className="composer-send" onClick={handleSubmit} disabled={disabled}>
          Ask
        </button>
      </div>
    </div>
  );
}
