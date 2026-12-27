"""
Phase 2: parse a Python file with the ast module and extract every
top-level function, class, and method as a self-contained "chunk" —
name, type, line range, and source text — to use as retrieval units later.
"""

import ast
from dataclasses import dataclass
from pathlib import Path

from paths import TARGET_REPOS_DIR

FILE_PATH = "target_repos/click/src/click/utils.py"


@dataclass
class Chunk:
    name: str
    type: str  # "function", "class", or "method"
    lineno: int
    end_lineno: int
    source: str
    file: str = ""  # which file this chunk came from; "" when not yet known


# `async def` is a different node type in Python's syntax tree
# (AsyncFunctionDef) than a plain `def` (FunctionDef). Checking for both
# matters: async-heavy codebases like FastAPI were otherwise silently
# missing most of their functions from the index.
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


def is_overload_stub(node) -> bool:
    """`@overload` / `@typing.overload` declarations only describe types for
    type checkers; the real function comes after them. Indexing them adds
    near-duplicate chunks with no behaviour in them (click's
    get_current_context had 3 chunks, filling 3 of the 5 search slots)."""
    for d in node.decorator_list:
        name = d.attr if isinstance(d, ast.Attribute) else getattr(d, "id", None)
        if name == "overload":
            return True
    return False


def class_header(source: str, node: ast.ClassDef) -> tuple[int, str]:
    """The class's own part: the `class` line, docstring and class-level
    attributes, stopping just before the first method (or its decorators).
    Methods are chunked separately, so a chunk holding the whole class
    would repeat all of them, and in a big class (FastAPI's APIRouter is
    ~4,600 lines) it matches almost any search and floods the prompt.
    Returns (last line of the header, header source)."""
    methods = [sub for sub in node.body if isinstance(sub, FUNCTION_NODES)]
    if not methods:
        return node.end_lineno, ast.get_source_segment(source, node)

    first = methods[0]
    first_line = min([first.lineno] + [d.lineno for d in first.decorator_list])
    lines = source.splitlines()[node.lineno - 1 : first_line - 1]
    while lines and not lines[-1].strip():  # drop blank lines before the first method
        lines.pop()
    return node.lineno + len(lines) - 1, "\n".join(lines)


def embedding_text(chunk: Chunk) -> str:
    """The text that gets embedded (and hashed into the chunk's id): the
    source with a short header naming the file and the full name. A
    method's own code never says which class or file it belongs to
    (HTTPBasic.__call__ doesn't contain the word "HTTPBasic"), so without
    the header a question naming the class can't find the method.
    The path is relative to target_repos/, so ids don't depend on where
    the project sits on disk (the deployed server has a different path)."""
    path = Path(chunk.file)
    if path.is_absolute() and path.is_relative_to(TARGET_REPOS_DIR):
        path = path.relative_to(TARGET_REPOS_DIR)
    return f"# {path}\n# {chunk.type} {chunk.name}\n{chunk.source}"


def extract_chunks(source: str, file_path: str = "") -> list[Chunk]:
    tree = ast.parse(source)
    chunks = []

    for node in tree.body:
        if isinstance(node, FUNCTION_NODES) and not is_overload_stub(node):
            chunks.append(
                Chunk(
                    name=node.name,
                    type="function",
                    lineno=node.lineno,
                    end_lineno=node.end_lineno,
                    source=ast.get_source_segment(source, node),
                    file=file_path,
                )
            )
        elif isinstance(node, ast.ClassDef):
            header_end, header_source = class_header(source, node)
            chunks.append(
                Chunk(
                    name=node.name,
                    type="class",
                    lineno=node.lineno,
                    end_lineno=header_end,
                    source=header_source,
                    file=file_path,
                )
            )
            for sub in node.body:
                if isinstance(sub, FUNCTION_NODES) and not is_overload_stub(sub):
                    chunks.append(
                        Chunk(
                            name=f"{node.name}.{sub.name}",
                            type="method",
                            lineno=sub.lineno,
                            end_lineno=sub.end_lineno,
                            source=ast.get_source_segment(source, sub),
                            file=file_path,
                        )
                    )

    return chunks


if __name__ == "__main__":
    with open(FILE_PATH, "r") as f:
        source = f.read()

    chunks = extract_chunks(source)

    for chunk in chunks:
        print(f"{chunk.type}: {chunk.name} (lines {chunk.lineno}-{chunk.end_lineno})")
        print("-" * 40)
        print(chunk.source)
        print()
