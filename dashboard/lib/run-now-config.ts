/** True when Vercel has both env vars; the token itself never leaves the server. */
export function runNowConfigured(): boolean {
  return Boolean(process.env.GITHUB_REPO && process.env.GITHUB_DISPATCH_TOKEN);
}
