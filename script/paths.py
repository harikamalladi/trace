"""
Phase 12: every path the project needs, anchored to this file's own
location rather than the current working directory — so the project
works the same whether it's launched as a CLI script from ~/trace or as
a web server started from anywhere else.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TARGET_REPOS_DIR = PROJECT_ROOT / "target_repos"
CHROMA_DIR = PROJECT_ROOT / "chroma_store"
