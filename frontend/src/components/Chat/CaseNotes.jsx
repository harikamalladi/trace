import "./CaseNotes.css";

export default function CaseNotes({ caseNotes }) {
  if (!caseNotes || caseNotes.length === 0) return null;

  return (
    <details className="case-notes">
      <summary>
        <svg className="chev" width="10" height="10" viewBox="0 0 16 16" fill="none">
          <path d="M6 4l4 4-4 4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
        Case notes · {caseNotes.length} step{caseNotes.length === 1 ? "" : "s"}
      </summary>
      <div className="case-notes-body">
        {caseNotes.map((step, i) => (
          <div className="step" key={i}>
            <b>{step.tool_name}</b>({JSON.stringify(step.args)}) &rarr; {step.result_summary}
          </div>
        ))}
      </div>
    </details>
  );
}
