"""
Phase 11: clone any GitHub repo on demand instead of only working with
the hardcoded target_repos/click clone.
"""

import subprocess
from pathlib import Path

from paths import TARGET_REPOS_DIR


def _normalize(url: str) -> str:
    """'https://github.com/Pallets/click.git/' -> 'github.com/pallets/click'"""
    url = url.strip().rstrip("/").removesuffix(".git").lower()
    return url.split("://", 1)[-1]


def _owner_and_repo(url: str) -> tuple[str, str]:
    parts = _normalize(url).split("/")
    return parts[-2], parts[-1]


def _cloned_from(path: Path) -> str | None:
    """The URL an existing clone came from, or None if it isn't a git clone."""
    result = subprocess.run(
        ["git", "-C", str(path), "config", "--get", "remote.origin.url"],
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() or None


def repo_name_from_url(url: str) -> str:
    """The name a repo is stored under: 'https://github.com/pallets/click' -> 'click'.

    The plain repo name is kept when it's free or already holds this same
    repo, so existing clones and their embeddings keep working. A
    different owner's repo with a name that's taken gets 'owner__repo'
    instead (GitHub usernames can't contain '_', so '__' is unambiguous).
    Without this, adding someone-else/click silently answered about
    pallets/click."""
    owner, repo = _owner_and_repo(url)
    for name in (repo, f"{owner}__{repo}"):
        path = TARGET_REPOS_DIR / name
        if not path.exists():
            return name
        existing = _cloned_from(path)
        if existing and _normalize(existing) == _normalize(url):
            return name
    raise ValueError(f"Can't store {url}: both '{repo}' and '{owner}__{repo}' hold a different repo")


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
