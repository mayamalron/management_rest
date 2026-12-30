import { he } from "../i18n/he";

/** Thin fetch wrapper: same-origin cookies + double-submit CSRF header. */

const CSRF_COOKIE = "csrf_token";
const CSRF_HEADER = "X-CSRF-Token";
const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;
  constructor(status: number, detail: unknown) {
    super(`API error ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${name}=`))
    ?.slice(name.length + 1);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  // The browser sets the type of a form upload itself.
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  if (!SAFE.has(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) headers.set(CSRF_HEADER, decodeURIComponent(csrf));
  }

  const res = await fetch(`/api${path}`, { ...init, method, headers, credentials: "same-origin" });
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") ?? "";
  if (res.ok && type.includes("html")) return (await res.text()) as T;
  const body = type.includes("json") ? await res.json() : null;
  if (!res.ok) throw new ApiError(res.status, body?.detail ?? body);
  return body as T;
}

/** Hebrew text for a failed request. */
export function errorText(e: unknown): string {
  if (!(e instanceof ApiError)) return he.errors.generic!;
  if (typeof e.detail === "string" && he.errors[e.detail]) return he.errors[e.detail]!;
  return e.status === 422 ? he.errors.invalid! : he.errors.generic!;
}
