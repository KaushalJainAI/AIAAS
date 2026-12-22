/** The same shape the server accepts (`Backend/workspaces/github.py::parse_repo`). It decides the rest. */
const REPO_URL = /^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+?(?:\.git)?\/?$/;

export function isGitHubRepoUrl(url: string): boolean {
  return REPO_URL.test(url.trim());
}
