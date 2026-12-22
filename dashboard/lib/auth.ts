export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) {
    return "/";
  }
  if (raw === "/login" || raw.startsWith("/login?") || raw.startsWith("/auth/")) {
    return "/";
  }
  return raw;
}
