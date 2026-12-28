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
    type: str  # "function", "class", "method", or "module" (code outside any def/class)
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


MODULE_CHUNK_MAX_LINES = 60


def _is_import_only(statements) -> bool:
    return all(isinstance(n, (ast.Import, ast.ImportFrom, ast.Pass)) for n in statements)


def is_noise(node) -> bool:
    """Module-level statements not worth their own chunk: imports, the module
    docstring or bare strings, and import-only blocks such as
    `if TYPE_CHECKING:` or `try: import x / except ImportError: ...`.
    Imports are still found by find_references; as search results they
    only crowd out real code."""
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
        return True
    if isinstance(node, ast.If):
        return _is_import_only(node.body + node.orelse)
    if isinstance(node, ast.Try):
        inner = node.body + node.orelse + node.finalbody + [n for h in node.handlers for n in h.body]
        return _is_import_only(inner)
    return False


def _assigned_names(statements) -> list[str]:
    names = []
    for n in statements:
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.AnnAssign, ast.AugAssign)) else []
        for t in targets:
            for sub in ast.walk(t):
                if isinstance(sub, ast.Name) and sub.id not in names:
                    names.append(sub.id)
    return names


def _module_chunk(statements, source_lines: list[str], file_path: str) -> Chunk:
    start, end = statements[0].lineno, statements[-1].end_lineno
    names = _assigned_names(statements)
    stem = Path(file_path).stem or "module"
    if names:
        name = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")
    else:
        name = f"{stem} module-level code"
    return Chunk(
        name=name,
        type="module",
        lineno=start,
        end_lineno=end,
        source="\n".join(source_lines[start - 1 : end]),
        file=file_path,
    )


def module_level_chunks(source: str, tree: ast.Module, file_path: str = "") -> list[Chunk]:
    """Code that lives outside every function and class: settings, constants,
    `app = FastAPI()`, route registration, `__all__`... Without these chunks
    a question like "what's the default timeout?" had nothing to find.
    Consecutive statements are grouped (any def, class or import between
    them starts a new group), at most MODULE_CHUNK_MAX_LINES lines each."""
    source_lines = source.splitlines()
    chunks, group = [], []

    def flush():
        if group:
            chunks.append(_module_chunk(group, source_lines, file_path))
            group.clear()

    for node in tree.body:
        if isinstance(node, (*FUNCTION_NODES, ast.ClassDef)) or is_noise(node):
            flush()
            continue
        if group and node.end_lineno - group[0].lineno + 1 > MODULE_CHUNK_MAX_LINES:
            flush()
        group.append(node)
    flush()
    return chunks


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

    chunks.extend(module_level_chunks(source, tree, file_path))
    chunks.sort(key=lambda c: c.lineno)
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
