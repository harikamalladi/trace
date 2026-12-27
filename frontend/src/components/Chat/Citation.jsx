import "./Citation.css";

// Citations can name a file as an absolute path or as target_repos/<repo>/...;
// the chip only needs the file's own name to stay short.
function shortFile(path) {
  return path.split("/").pop();
}

export default function Citation({ citation, active, onClick }) {
  const { lineno, end_lineno } = citation;
  const lines = lineno === end_lineno ? `${lineno}` : `${lineno}–${end_lineno}`;
  return (
    <button className="cite" aria-pressed={active} onClick={() => onClick(citation)}>
      <span className="cite-name">{citation.chunk_name}</span>
      <span className="cite-loc">
        {shortFile(citation.file)}:{lines}
      </span>
    </button>
  );
}
