import { useRef } from "react";
import "./Splitter.css";

// A thin vertical handle between two columns. Dragging reports the pointer's
// x position; the arrow keys nudge it, so it works without a mouse too.
export default function Splitter({ label, onDragStart, onDrag, onNudge, onReset }) {
  const dragging = useRef(false);

  function handlePointerDown(e) {
    e.preventDefault();
    dragging.current = true;
    onDragStart?.();
    e.currentTarget.setPointerCapture(e.pointerId);
    document.body.classList.add("is-resizing");
  }

  function handlePointerMove(e) {
    if (dragging.current) onDrag(e.clientX);
  }

  function stop(e) {
    if (!dragging.current) return;
    dragging.current = false;
    e.currentTarget.releasePointerCapture(e.pointerId);
    document.body.classList.remove("is-resizing");
  }

  function handleKeyDown(e) {
    if (e.key === "ArrowLeft") onNudge(-24);
    else if (e.key === "ArrowRight") onNudge(24);
    else return;
    e.preventDefault();
  }

  return (
    <div
      className="splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      tabIndex={0}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={stop}
      onPointerCancel={stop}
      onDoubleClick={onReset}
      onKeyDown={handleKeyDown}
    />
  );
}
