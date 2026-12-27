import "./CaseNotes.css";

// Tool arguments can hold an absolute path or target_repos/<repo>/...;
// show them relative to the repo so the step reads like the code it touched.
function shortArg(value) {
  return String(value).replace(/^.*target_repos\/[^/]+\//, "");
}

function formatCall(step) {
  const args = Object.values(step.args || {}).map((v) => JSON.stringify(shortArg(v)));
  return `${step.tool_name}(${args.join(", ")})`;
}

export default function CaseNotes({ caseNotes }) {
  if (!caseNotes || caseNotes.length === 0) return null;
  const n = caseNotes.length;

  return (
    <details className="casenotes" open>
      <summary>
        Searched the whole repo in {n} step{n === 1 ? "" : "s"}
      </summary>
      <ol className="steps">
        {caseNotes.map((step, i) => (
          <li key={i}>
            <span className="step-call">{formatCall(step)}</span>
            <span className="step-result">{step.result_summary}</span>
          </li>
        ))}
      </ol>
    </details>
  );
}
