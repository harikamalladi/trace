import Citation from "./Citation";
import CaseNotes from "./CaseNotes";
import "./Turn.css";

function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// The backend gives us plain answer text plus a separate citations list
// — no marked positions for where each one applies. Most of the time a
// citation's chunk_name genuinely appears as a word in the prose (the
// model is explaining that function), so we turn the first such
// occurrence into a clickable link. Anything that doesn't literally
// appear gets listed separately below, so a citation is never silently
// dropped just because the wording didn't happen to match.
function renderAnswerWithCitations(answer, citations, onCitationClick) {
  const matches = [];
  for (const citation of citations) {
    const pattern = new RegExp(`\\b${escapeRegExp(citation.chunk_name)}\\b`);
    const match = pattern.exec(answer);
    if (match) {
      matches.push({ start: match.index, end: match.index + match[0].length, citation });
    }
  }
  matches.sort((a, b) => a.start - b.start);

  const nonOverlapping = [];
  let lastEnd = -1;
  for (const m of matches) {
    if (m.start >= lastEnd) {
      nonOverlapping.push(m);
      lastEnd = m.end;
    }
  }

  const pieces = [];
  let cursor = 0;
  nonOverlapping.forEach((m, i) => {
    if (m.start > cursor) pieces.push(answer.slice(cursor, m.start));
    pieces.push(<Citation key={i} citation={m.citation} onClick={onCitationClick} />);
    cursor = m.end;
  });
  if (cursor < answer.length) pieces.push(answer.slice(cursor));

  const matchedNames = new Set(nonOverlapping.map((m) => m.citation.chunk_name));
  const unmatched = citations.filter((c) => !matchedNames.has(c.chunk_name));

  return { pieces, unmatched };
}

export default function Turn({ turn, onCitationClick }) {
  if (!turn.answer) {
    return (
      <div className="turn">
        <div className="turn-question">{turn.question}</div>
        {turn.loading && <div className="turn-thinking">Thinking…</div>}
      </div>
    );
  }

  const { pieces, unmatched } = renderAnswerWithCitations(turn.answer, turn.citations, onCitationClick);

  return (
    <div className="turn">
      <div className="turn-question">{turn.question}</div>
      <div className="turn-answer-label">Trace found —</div>
      <div className="turn-answer">
        <p>{pieces}</p>
        {unmatched.length > 0 && (
          <p className="turn-answer-sources">
            Also see:{" "}
            {unmatched.map((c, i) => (
              <span key={c.chunk_name}>
                <Citation citation={c} onClick={onCitationClick} />
                {i < unmatched.length - 1 ? ", " : ""}
              </span>
            ))}
          </p>
        )}
      </div>
      <CaseNotes caseNotes={turn.case_notes} />
    </div>
  );
}
