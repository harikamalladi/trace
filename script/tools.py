"""
Phase 5, step 1: plain Python tool functions, no model involved yet.
read_file and find_references are restricted to target_repos/ so the
model (once wired up) can't read anything outside the sandboxed repo.
"""

import re
from pathlib import Path

ROOT_DIR = Path("target_repos").resolve()


def set_sandbox_root(path: str) -> None:
    """Narrow the tools' sandbox boundary to one specific repo. Called by
    our own code before handing the tools to the model — never exposed
    to the model as a tool argument, since the model should never be
    able to move its own fence."""
    global ROOT_DIR
    ROOT_DIR = Path(path).resolve()


def read_file(path: str) -> str:
    """Read the full contents of a file inside the target repository.

    Use this when you need to see an entire file rather than a single
    function or class, for example to understand imports, module-level
    constants, or how multiple functions in the file relate to each other.

    Args:
        path: Path to the file, relative to the repo root or absolute,
            e.g. "target_repos/click/src/click/utils.py".
    """
    resolved = Path(path).resolve()

    if not resolved.is_relative_to(ROOT_DIR):
        raise ValueError(f"Access denied: '{path}' is outside {ROOT_DIR}")

    if not resolved.is_file():
        raise FileNotFoundError(f"No such file: {path}")

    return resolved.read_text()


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
    pattern = re.compile(rf"\b{re.escape(symbol_name)}\b")
    matches = []

    for py_file in ROOT_DIR.rglob("*.py"):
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
