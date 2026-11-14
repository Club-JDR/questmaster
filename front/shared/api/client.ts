/**
 * Typed client for the QuestMaster API (`/api/v1/`, same origin).
 *
 * Owns the access token: kept in memory only (never in storage, user-written
 * Markdown is rendered on the site), obtained and renewed through
 * `POST /auth/refresh/`, which reads the `HttpOnly` refresh cookie. Paths and
 * response types come from `schema.d.ts`, generated from `docs/api/openapi.yml`:
 * an API change that breaks a page fails the front build.
 */

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

const API_ROOT = "/api/v1";
// Renew a little before expiry, so a request never leaves with a dying token.
const EXPIRY_MARGIN_MS = 30_000;

/** Paths that answer a GET. */
type GetPath = {
  [P in keyof paths]: paths[P] extends { get: { responses: { 200: unknown } } } ? P : never;
}[keyof paths];

type JsonOf<R> = R extends { content: { "application/json": infer T } } ? T : never;

/** JSON body of a path's `200` GET response. */
export type GetResponse<P extends GetPath> = paths[P] extends {
  get: { responses: { 200: infer R } };
}
  ? JsonOf<R>
  : never;

/** `{name}` placeholders of a path template. */
type PathParams<P extends string> = P extends `${string}{${infer Name}}${infer Rest}`
  ? Record<Name, string | number> & PathParams<Rest>
  : unknown;

/** An API error, with the `code` of the JSON error body (`api/errors.py`). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

let accessToken: string | null = null;
let expiresAt = 0;
let pendingRefresh: Promise<boolean> | null = null;

async function readError(response: Response): Promise<ApiError> {
  let code = "HTTP_ERROR";
  let message = response.statusText;
  try {
    const body = (await response.json()) as { code?: string; error?: string };
    code = body.code ?? code;
    message = body.error ?? message;
  } catch {
    // Not a JSON error body (proxy page, network error page...): keep the status.
  }
  return new ApiError(response.status, code, message);
}

async function requestRefresh(): Promise<Response> {
  return fetch(`${API_ROOT}/auth/refresh/`, { method: "POST", credentials: "same-origin" });
}

async function doRefresh(): Promise<boolean> {
  let response = await requestRefresh();
  if (response.status === 403) {
    const error = await readError(response);
    // Another tab rotated the cookie first: the browser now holds the new one.
    if (error.code === "REFRESH_TOKEN_ROTATED") response = await requestRefresh();
  }
  if (!response.ok) {
    accessToken = null;
    expiresAt = 0;
    return false;
  }
  const body = (await response.json()) as Schemas["TokenResponse"];
  accessToken = body.access_token;
  expiresAt = Date.now() + body.expires_in * 1000;
  return true;
}

/**
 * Get a fresh access token from the refresh cookie.
 *
 * Concurrent callers share one request (the refresh token is single-use).
 *
 * @returns Whether the browser holds a valid session.
 */
export function refresh(): Promise<boolean> {
  pendingRefresh ??= doRefresh().finally(() => {
    pendingRefresh = null;
  });
  return pendingRefresh;
}

function hasFreshToken(): boolean {
  return accessToken !== null && Date.now() < expiresAt - EXPIRY_MARGIN_MS;
}

function buildUrl(path: string, params: Record<string, string | number> = {}): string {
  const filled = path.replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = params[name];
    if (value === undefined) throw new Error(`Missing path parameter "${name}" for ${path}`);
    return encodeURIComponent(String(value));
  });
  return `${API_ROOT}${filled}`;
}

async function send(url: string): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  return fetch(url, { headers, credentials: "omit" });
}

/**
 * GET an API path, authenticated when the browser holds a session.
 *
 * @param path - Path template from the spec, e.g. `/special-events/{id}/leaderboard/`.
 * @param params - Values of the template's `{placeholders}`.
 * @returns The parsed JSON body.
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiGet<P extends GetPath>(
  path: P,
  ...params: unknown extends PathParams<P> ? [] : [PathParams<P>]
): Promise<GetResponse<P>> {
  const url = buildUrl(path, params[0] as Record<string, string | number> | undefined);
  if (!hasFreshToken()) await refresh();
  let response = await send(url);
  // The token died in flight, or was revoked: renew it once and retry.
  if (response.status === 403 && accessToken && (await refresh())) response = await send(url);
  if (!response.ok) throw await readError(response);
  return (await response.json()) as GetResponse<P>;
}

/** Forget the in-memory token (tests, logout). */
export function resetSession(): void {
  accessToken = null;
  expiresAt = 0;
  pendingRefresh = null;
}
