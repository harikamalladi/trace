"""
Phase 8: puts the demo data in place while the server image is being built.

1. Clones click, markupsafe and fastapi at the exact commits in
   eval/repos.json (only that one commit, not their whole history).
2. Downloads the stored embeddings (chroma_store) from DEMO_DATA_URL and
   checks the file against DEMO_DATA_SHA256, so a wrong or damaged
   download stops the build instead of starting a server that would
   quietly embed everything again and use up the free quota.

The embeddings aren't in git (CLAUDE.md: chroma_store/ is data, not code),
so they're published as a file on the GitHub release "demo-data".
Any failure raises and fails the build: no silent fallbacks.
"""

import hashlib
import json
import os
import subprocess
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET_REPOS = ROOT / "target_repos"


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True)


def clone_at(name: str, url: str, commit: str) -> None:
    path = TARGET_REPOS / name
    path.mkdir(parents=True)
    git("init", "--quiet", cwd=path)
    git("remote", "add", "origin", url, cwd=path)  # repo_manager checks this to know which repo it is
    git("fetch", "--quiet", "--depth", "1", "origin", commit, cwd=path)
    git("checkout", "--quiet", "FETCH_HEAD", cwd=path)
    print(f"{name}: {url} at {commit[:10]}")


def fetch_embeddings(url: str, expected_sha256: str) -> None:
    archive = ROOT / "demo-data.tar.gz"
    urllib.request.urlretrieve(url, archive)
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != expected_sha256:
        raise SystemExit(f"demo-data.tar.gz has sha256 {actual}, expected {expected_sha256}")
    with tarfile.open(archive) as tar:
        tar.extractall(ROOT, filter="data")  # "data" refuses paths that escape ROOT
    archive.unlink()
    print(f"embeddings: {sum(1 for _ in (ROOT / 'chroma_store').rglob('*'))} files in chroma_store/")


if __name__ == "__main__":
    repos = json.loads((ROOT / "eval" / "repos.json").read_text())["repos"]
    for name, info in repos.items():
        clone_at(name, info["url"], info["commit"])
    fetch_embeddings(os.environ["DEMO_DATA_URL"], os.environ["DEMO_DATA_SHA256"])
