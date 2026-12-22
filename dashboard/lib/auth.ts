const BASE = "http://localhost";

/** Same-origin relative path to go to after login; anything else falls back to "/". */
export function safeNextPath(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith("/") || /[\u0000-\u001f\u007f\\]/.test(raw)) {
    return "/";
  }
  let url: URL;
  try {
    url = new URL(raw, BASE);
  } catch {
    return "/";
  }
  if (url.origin !== BASE) {
    return "/";
  }
  const path = url.pathname + url.search + url.hash;
  if (path.startsWith("//") || path === "/login" || path.startsWith("/login?") || path.startsWith("/auth/")) {
    return "/";
  }
  return path;
}
