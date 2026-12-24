const REPO_RE = /^[\w.-]+\/[\w.-]+$/;

/** Build the GitHub workflow_dispatch request for the bot's workers.yml (server-side only). */
export function buildDispatchRequest(repo: string, token: string): { url: string; init: RequestInit } {
  if (!REPO_RE.test(repo) || repo.includes("..")) {
    throw new Error("invalid GITHUB_REPO");
  }
  return {
    url: `https://api.github.com/repos/${repo}/actions/workflows/workers.yml/dispatches`,
    init: {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "master", inputs: { dry_run: "false" } }),
    },
  };
}
