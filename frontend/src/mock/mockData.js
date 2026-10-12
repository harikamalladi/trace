// Phase 16: local example data matching the approved static mockup —
// real content from earlier phases (actual echo()/make_str Q&A, actual
// line numbers), shaped exactly like the real backend's EngineAnswer
// (script/answer_engine.py) and CaseStep (script/agent_loop.py), so
// Phase 17 is a clean swap for real fetch calls, not a rework.

export const mockRepos = [
  { repo_name: "click", status: "done" },
  { repo_name: "markupsafe", status: "done" },
];

export const mockTurns = [
  {
    question: "How does echo() decide whether to write output as text or as bytes?",
    answer:
      "The echo function decides whether to write output as bytes by checking if the prepared output object is an instance of bytes or bytearray. If it is, it attempts to find a binary stream and writes the bytes directly to it.",
    citations: [{ chunk_name: "echo", lineno: 329, end_lineno: 335 }],
    path: "fast",
    case_notes: [], // real fast path always returns no case notes — it's a single retrieve+answer call, nothing step-by-step to show
  },
  {
    question: "What else in the codebase calls make_str, and what for?",
    answer:
      "Only one function elsewhere calls make_str: Group.resolve_command in core.py, line 2097. It converts the first command-line argument into a valid string before looking up the matching subcommand.",
    citations: [{ chunk_name: "make_str", lineno: 52, end_lineno: 52 }],
    path: "escalated",
    case_notes: [
      { tool_name: "find_references", args: { symbol_name: "make_str" }, result_summary: "1 match, core.py:2097" },
      { tool_name: "read_file", args: { path: "core.py" }, result_summary: "confirmed caller: Group.resolve_command" },
    ],
  },
];

export const mockFile = {
  path: "click/src/click/utils.py",
  lines: [
    [320, "        if isinstance(out, str):"],
    [321, '            out += "\\n"'],
    [322, "        else:"],
    [323, '            out += b"\\n"'],
    [324, ""],
    [325, "    if not out:"],
    [326, "        file.flush()"],
    [327, "        return"],
    [328, ""],
    [329, "    if isinstance(out, (bytes, bytearray)):"],
    [330, "        binary_file = _find_binary_writer(file)"],
    [331, "        if binary_file is not None:"],
    [332, "            file.flush()"],
    [333, "            binary_file.write(out)"],
    [334, "            binary_file.flush()"],
    [335, "            return"],
    [336, ""],
    [337, "    elif should_strip_ansi(file, resolve_color_default(color)):"],
    [338, "        out = strip_ansi(out)"],
  ],
};
