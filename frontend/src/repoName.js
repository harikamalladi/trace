// Repos are stored as "click", or "owner__click" when another owner's click
// already took the plain name. People read it as owner/repo.
export function displayName(repoName) {
  return repoName.replace("__", "/");
}
