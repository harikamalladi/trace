// A tiny, quiet Python highlighter: keywords, strings and comments only.
// Line by line, so a string spanning several lines (a docstring) shows
// as plain text after its first line. That's fine for a reading view,
// and it keeps us from shipping a whole syntax-highlighting library.

const KEYWORDS = new Set([
  "def", "class", "return", "if", "elif", "else", "for", "while", "in", "is", "not",
  "and", "or", "with", "as", "try", "except", "finally", "raise", "import", "from",
  "match", "case", "None", "True", "False", "async", "await", "yield", "lambda",
  "pass", "break", "continue", "global", "nonlocal", "del", "assert",
]);

// Returns [{ kind: "k" | "s" | "c" | null, text }] for one line of code.
export function tokenizeLine(line) {
  const tokens = [];
  let plain = "";
  const flushPlain = () => {
    if (!plain) return;
    // split plain text into words so keywords can be marked
    for (const part of plain.split(/(\b[A-Za-z_]+\b)/)) {
      if (part) tokens.push({ kind: KEYWORDS.has(part) ? "k" : null, text: part });
    }
    plain = "";
  };

  let i = 0;
  while (i < line.length) {
    const ch = line[i];
    if (ch === "#") {
      flushPlain();
      tokens.push({ kind: "c", text: line.slice(i) });
      return tokens;
    }
    if (ch === '"' || ch === "'") {
      flushPlain();
      const triple = line.startsWith(ch.repeat(3), i);
      const quote = triple ? ch.repeat(3) : ch;
      let j = i + quote.length;
      while (j < line.length && !line.startsWith(quote, j)) {
        j += line[j] === "\\" ? 2 : 1;
      }
      j = Math.min(line.length, j + quote.length);
      tokens.push({ kind: "s", text: line.slice(i, j) });
      i = j;
      continue;
    }
    plain += ch;
    i++;
  }
  flushPlain();
  return tokens;
}
