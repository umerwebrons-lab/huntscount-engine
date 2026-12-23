export const SESSION_COOKIE = "hs_session";

export function apiUrl(path: string): string {
  return `${process.env.HS_API_URL ?? "http://127.0.0.1:8000"}/api/v1/${path}`;
}

/** Rejects cross-site writes: browsers always send Origin on non-GET fetches. */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}

/** Only plain path segments reach the API, and never the sign-in endpoints. */
export function proxyPath(segments: string[]): string | null {
  if (segments[0] === "auth") return null;
  if (!segments.every((s) => /^[A-Za-z0-9_-]+$/.test(s))) return null;
  return segments.join("/");
}
