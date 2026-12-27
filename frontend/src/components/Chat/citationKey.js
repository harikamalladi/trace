// One id per citation, used to know which chip is active.
export function citationKey(c) {
  return `${c.file}:${c.lineno}-${c.end_lineno}`;
}
