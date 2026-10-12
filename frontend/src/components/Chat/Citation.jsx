import "./Citation.css";

export default function Citation({ citation, onClick }) {
  return (
    <button className="cite" onClick={() => onClick(citation)}>
      {citation.chunk_name}
    </button>
  );
}
