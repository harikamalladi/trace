// Phase 17: thin wrappers around the real FastAPI backend (Phase 15).
// Every call goes through "/api/..." — Vite's dev proxy (vite.config.js)
// forwards that to http://localhost:8000 so the browser never makes a
// cross-origin request at all.

const BASE = "/api";

async function handleResponse(response) {
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      // response wasn't JSON — keep the plain status text
    }
    throw new Error(detail);
  }
  return response.json();
}

export function listRepos() {
  return fetch(`${BASE}/repos`).then(handleResponse);
}

export function addRepo(repoUrl) {
  return fetch(`${BASE}/repos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repoUrl }),
  }).then(handleResponse);
}

export function getStatus(repoName) {
  return fetch(`${BASE}/repos/${repoName}/status`).then(handleResponse);
}

export function askQuestion(repoName, question) {
  return fetch(`${BASE}/repos/${repoName}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  }).then(handleResponse);
}

export function getFile(repoName, path) {
  return fetch(`${BASE}/repos/${repoName}/file?path=${encodeURIComponent(path)}`).then(handleResponse);
}

export function listFiles(repoName) {
  return fetch(`${BASE}/repos/${repoName}/files`).then(handleResponse);
}
