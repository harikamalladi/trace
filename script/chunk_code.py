"""
Phase 2: parse a Python file with the ast module and extract every
top-level function, class, and method as a self-contained "chunk" —
name, type, line range, and source text — to use as retrieval units later.
"""

import ast
from dataclasses import dataclass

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


def extract_chunks(source: str, file_path: str = "") -> list[Chunk]:
    tree = ast.parse(source)
    chunks = []

    for node in tree.body:
        if isinstance(node, FUNCTION_NODES):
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
            chunks.append(
                Chunk(
                    name=node.name,
                    type="class",
                    lineno=node.lineno,
                    end_lineno=node.end_lineno,
                    source=ast.get_source_segment(source, node),
                    file=file_path,
                )
            )
            for sub in node.body:
                if isinstance(sub, FUNCTION_NODES):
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
