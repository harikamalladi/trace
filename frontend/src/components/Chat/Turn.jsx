import Citation from "./Citation";
import { citationKey } from "./citationKey";
import CaseNotes from "./CaseNotes";
import "./Turn.css";

// Answers often name code in `backticks`; show those as inline code.
function renderAnswer(text) {
  return text.split(/(`[^`]+`)/).map((part, i) =>
    part.startsWith("`") && part.endsWith("`") && part.length > 2 ? <code key={i}>{part.slice(1, -1)}</code> : part
  );
}

function howItWasFound(turn) {
  const seconds = turn.seconds != null ? ` ${turn.seconds.toFixed(1)} s.` : "";
  if (turn.path === "escalated") {
    return `The closest pieces of code weren't enough, so Trace searched the whole repo.${seconds}`;
  }
  return turn.seconds != null
    ? `Answered in ${turn.seconds.toFixed(1)} s from the 5 closest pieces of code.`
    : "Answered from the 5 closest pieces of code.";
}

export default function Turn({ turn, activeKey, onCitationClick }) {
  return (
    <article className="turn">
      <p className="turn-question">{turn.question}</p>

      {turn.loading && (
        <p className="turn-thinking" role="status">
          <span className="lamp" aria-hidden="true" />
          Searching the code…
        </p>
      )}

      {turn.error && <p className="turn-error">{turn.error}</p>}

      {turn.answer && (
        <>
          <p className="turn-answer">{renderAnswer(turn.answer)}</p>
          {turn.citations.length > 0 && (
            <ul className="evidence">
              {turn.citations.map((c) => (
                <li key={citationKey(c)}>
                  <Citation citation={c} active={activeKey === citationKey(c)} onClick={onCitationClick} />
                </li>
              ))}
            </ul>
          )}
          <CaseNotes caseNotes={turn.case_notes} />
          <p className="turn-how">{howItWasFound(turn)}</p>
        </>
      )}
    </article>
  );
}
