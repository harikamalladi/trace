"""
Phase 11: clone any GitHub repo on demand instead of only working with
the hardcoded target_repos/click clone.
"""

import subprocess
from pathlib import Path

TARGET_REPOS_DIR = Path("target_repos")


def repo_name_from_url(url: str) -> str:
    """'https://github.com/pallets/click.git' -> 'click'"""
    return url.rstrip("/").split("/")[-1].removesuffix(".git")


def clone_repo(url: str) -> Path:
    """Clone url into target_repos/<name> if not already present.
    Returns the local path either way."""
    name = repo_name_from_url(url)
    local_path = TARGET_REPOS_DIR / name

    if local_path.exists():
        print(f"{name} already cloned at {local_path}, skipping clone")
        return local_path

    print(f"cloning {url} -> {local_path}")
    subprocess.run(["git", "clone", url, str(local_path)], check=True)
    return local_path


if __name__ == "__main__":
    path = clone_repo("https://github.com/pallets/click.git")
    print(f"click is at: {path}")

    path = clone_repo("https://github.com/pallets/markupsafe.git")
    print(f"markupsafe is at: {path}")
