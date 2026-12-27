"""
Phase 5, step 1: plain Python tool functions, no model involved yet.
read_file and find_references are restricted to a sandbox root so the
model (once wired up) can't read anything outside the target repo.
"""

import re
from pathlib import Path

from paths import PROJECT_ROOT, TARGET_REPOS_DIR

ROOT_DIR = TARGET_REPOS_DIR.resolve()


def set_sandbox_root(path: str) -> None:
    """Narrow the tools' sandbox boundary to one specific repo. Called by
    our own code before handing the tools to the model — never exposed
    to the model as a tool argument, since the model should never be
    able to move its own fence.

    This is a shared, module-level setting — fine for a single CLI run,
    but unsafe if a server ever handled two requests for two different
    repos at the same time (one request could narrow the sandbox while
    the other is still relying on it). Kept for existing CLI scripts;
    new server code should use make_tools() below instead, which hands
    out an independent, request-scoped pair of tools."""
    global ROOT_DIR
    ROOT_DIR = Path(path).resolve()


def _resolve(path: str, root: Path) -> Path:
    """A relative path may be relative to the repo root ("src/click/utils.py")
    or to the project ("target_repos/click/src/click/utils.py"). Resolve it
    against those two, never against the process's working directory, which
    depends on where the server happened to be started."""
    p = Path(path)
    if p.is_absolute():
        return p.resolve()
    for base in (root, PROJECT_ROOT):
        candidate = (base / p).resolve()
        if candidate.is_file():
            return candidate
    return (root / p).resolve()


def read_source(path: str, root: Path) -> str:
    """The file's plain text, refusing anything outside the repo root.
    The web UI uses this directly; the model's read_file adds line numbers on top."""
    root = Path(root).resolve()
    resolved = _resolve(path, root)

    if not resolved.is_relative_to(root):
        raise ValueError(f"Access denied: '{path}' is outside {root}")

    if not resolved.is_file():
        raise FileNotFoundError(f"No such file: {path}")

    return resolved.read_text()


def _read_file_impl(path: str, root: Path) -> str:
    # Every line carries its number, so the model copies line numbers
    # for citations instead of counting lines (which it gets wrong).
    lines = read_source(path, root).splitlines()
    return "\n".join(f"{i:>5}| {line}" for i, line in enumerate(lines, start=1))


def _find_references_impl(symbol_name: str, root: Path) -> list[dict]:
    pattern = re.compile(rf"\b{re.escape(symbol_name)}\b")
    matches = []

    for py_file in root.rglob("*.py"):
        try:
            lines = py_file.read_text().splitlines()
        except (UnicodeDecodeError, OSError):
            continue

        for lineno, line in enumerate(lines, start=1):
            if pattern.search(line):
                matches.append(
                    {
                        "file": str(py_file),
                        "line": lineno,
                        "text": line.strip(),
                    }
                )

    return matches


def read_file(path: str) -> str:
    """Read the full contents of a file inside the target repository.

    Use this when you need to see an entire file rather than a single
    function or class, for example to understand imports, module-level
    constants, or how multiple functions in the file relate to each other.

    Args:
        path: Path to the file, relative to the repo root or absolute,
            e.g. "target_repos/click/src/click/utils.py".
    """
    return _read_file_impl(path, ROOT_DIR)


def find_references(symbol_name: str) -> list[dict]:
    """Find every line across the target repository that references a
    given function, class, or variable name.

    Use this when a question is about where or how often something is
    used elsewhere in the codebase (e.g. "what calls this function?"),
    since that is a literal-usage question, not a meaning-similarity one.

    Args:
        symbol_name: The exact function, class, or variable name to search
            for, e.g. "make_str".
    """
    return _find_references_impl(symbol_name, ROOT_DIR)


def make_tools(root: str) -> tuple:
    """Build an independent read_file/find_references pair sandboxed to
    `root`, with no shared state between calls — each caller gets its
    own private boundary, so concurrent requests for different repos
    never interfere with each other (unlike set_sandbox_root above).

    Each function below must be a real, standalone function (not just a
    reference to the module-level one) because Gemini's function-calling
    builds each tool's schema directly from its own signature and
    docstring — so the public shape has to match read_file/find_references
    above exactly, even though the sandbox boundary is different."""
    resolved_root = Path(root).resolve()

    def read_file(path: str) -> str:
        """Read the full contents of a file inside the target repository.

        Use this when you need to see an entire file rather than a single
        function or class, for example to understand imports, module-level
        constants, or how multiple functions in the file relate to each other.

        Args:
            path: Path to the file, relative to the repo root or absolute,
                e.g. "target_repos/click/src/click/utils.py".
        """
        return _read_file_impl(path, resolved_root)

    def find_references(symbol_name: str) -> list[dict]:
        """Find every line across the target repository that references a
        given function, class, or variable name.

        Use this when a question is about where or how often something is
        used elsewhere in the codebase (e.g. "what calls this function?"),
        since that is a literal-usage question, not a meaning-similarity one.

        Args:
            symbol_name: The exact function, class, or variable name to search
                for, e.g. "make_str".
        """
        return _find_references_impl(symbol_name, resolved_root)

    return read_file, find_references


if __name__ == "__main__":
    print("--- read_file test ---")
    content = read_file("target_repos/click/src/click/utils.py")
    print(f"Read {len(content)} characters")

    print("\n--- read_file safety test (should be denied) ---")
    try:
        read_file("../.env")
    except ValueError as e:
        print(f"Correctly denied: {e}")

    print("\n--- find_references test ---")
    matches = find_references("make_str")
    print(f"Found {len(matches)} references to 'make_str'")
    for m in matches[:5]:
        print(f"  {m['file']}:{m['line']}  {m['text']}")

    print("\n--- make_tools test ---")
    sandboxed_read, sandboxed_find = make_tools("target_repos/click")
    content = sandboxed_read("target_repos/click/src/click/utils.py")
    print(f"make_tools read_file: {len(content)} characters")
    try:
        sandboxed_read("target_repos/markupsafe/src/markupsafe/__init__.py")
        print("PROBLEM: read outside the narrowed sandbox")
    except ValueError as e:
        print(f"Correctly denied: {e}")
