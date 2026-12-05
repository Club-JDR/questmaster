/**
 * Typed client for the QuestMaster API (`/api/v1/`, same origin).
 *
 * Owns the access token: kept in memory only (never in storage, user-written
 * Markdown is rendered on the site), obtained and renewed through
 * `POST /auth/refresh/`, which reads the `HttpOnly` refresh cookie. Paths and
 * response types come from `schema.d.ts`, generated from `docs/api/openapi.yml`:
 * an API change that breaks a page fails the front build.
 */

import { clearCache } from "../resourceCache";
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

/** Paths that answer a POST with a JSON body. */
type PostPath = {
  [P in keyof paths]: paths[P] extends { post: { responses: { 200: unknown } } } ? P : never;
}[keyof paths];

/** JSON body of a path's `200` POST response. */
export type PostResponse<P extends PostPath> = paths[P] extends {
  post: { responses: { 200: infer R } };
}
  ? JsonOf<R>
  : never;

/** JSON request body of a path's POST. */
export type PostBody<P extends PostPath> = paths[P] extends {
  post: { requestBody: { content: { "application/json": infer B } } };
}
  ? B
  : never;

/** `{name}` placeholders of a path template. */
type PathParams<P extends string> = P extends `${string}{${infer Name}}${infer Rest}`
  ? Record<Name, string | number> & PathParams<Rest>
  : unknown;

/** Query-string values (undefined ones are left out, arrays repeat the key). */
export type Query = Record<string, string | number | readonly string[] | undefined>;

/** A GET's arguments: path parameters (required when the path has some), then the query. */
type GetArgs<P extends string> = unknown extends PathParams<P>
  ? [params?: Record<string, never>, query?: Query]
  : [params: PathParams<P>, query?: Query];

/** An API error, with the `code` of the JSON error body (`api/errors.py`). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    /** The error body's `details` (e.g. `field`, `overflow`), `{}` when absent. */
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

let accessToken: string | null = null;
let expiresAt = 0;
let pendingRefresh: Promise<boolean> | null = null;
// Whether this page load had a session, and what to do when the API ends it.
let sessionOpen = false;
let onLost: () => void = () => {};
// The API has no session for this browser: not asked again, a login being a full load.
let refused = false;

/** Refusals of `POST /auth/refresh/` that end the session, unlike an outage. */
const SESSION_OVER = new Set([
  "INVALID_REFRESH_TOKEN",
  "REFRESH_TOKEN_REUSED",
  "NOT_A_PLAYER",
  "NOT_AN_ADMIN",
]);

/**
 * Be told, once, when the API refuses to renew the session this page had.
 *
 * @param listener - Replaces the previous one.
 */
export function setSessionLostListener(listener: () => void): void {
  onLost = listener;
}

async function readError(response: Response): Promise<ApiError> {
  let code = "HTTP_ERROR";
  let message = response.statusText;
  let details: Record<string, unknown> = {};
  try {
    const body = (await response.json()) as {
      code?: string;
      error?: string;
      details?: Record<string, unknown>;
    };
    code = body.code ?? code;
    message = body.error ?? message;
    details = body.details ?? details;
  } catch {
    // Not a JSON error body (proxy page, network error page...): keep the status.
  }
  return new ApiError(response.status, code, message, details);
}

async function requestRefresh(): Promise<Response> {
  return fetch(`${API_ROOT}/auth/refresh/`, { method: "POST", credentials: "same-origin" });
}

async function doRefresh(): Promise<boolean> {
  // A network drop may have lost the answer after the API rotated the cookie: the
  // API lets the same one through again for a few seconds.
  const response = await requestRefresh().catch(requestRefresh);
  if (!response.ok) {
    accessToken = null;
    expiresAt = 0;
    const { code } = await readError(response);
    if (SESSION_OVER.has(code)) {
      refused = true;
      if (sessionOpen) {
        sessionOpen = false;
        onLost();
      }
    }
    return false;
  }
  const body = (await response.json()) as Schemas["TokenResponse"];
  accessToken = body.access_token;
  expiresAt = Date.now() + body.expires_in * 1000;
  sessionOpen = true;
  return true;
}

/**
 * Get a fresh access token from the refresh cookie.
 *
 * Concurrent callers share one request (the refresh token is single-use). Once the API
 * said there is no session, the answer stays for the page load.
 *
 * @returns Whether the browser holds a valid session.
 */
export function refresh(): Promise<boolean> {
  if (refused) return Promise.resolve(false);
  pendingRefresh ??= doRefresh().finally(() => {
    pendingRefresh = null;
  });
  return pendingRefresh;
}

function hasFreshToken(): boolean {
  return accessToken !== null && Date.now() < expiresAt - EXPIRY_MARGIN_MS;
}

function buildUrl(
  path: string,
  params: Record<string, string | number> = {},
  query: Query = {},
): string {
  const filled = path.replace(/\{(\w+)\}/g, (_, name: string) => {
    const value = params[name];
    if (value === undefined) throw new Error(`Missing path parameter "${name}" for ${path}`);
    return encodeURIComponent(String(value));
  });
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined) continue;
    if (Array.isArray(value)) for (const item of value) search.append(key, item);
    else search.set(key, String(value));
  }
  const queryString = search.toString();
  return queryString ? `${API_ROOT}${filled}?${queryString}` : `${API_ROOT}${filled}`;
}

async function send(url: string, init: { method?: string; body?: unknown } = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  // A FormData body (an upload) sets its own multipart Content-Type.
  const form = init.body instanceof FormData;
  let body: BodyInit | undefined;
  if (form) body = init.body as FormData;
  else if (init.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(init.body);
  }
  return fetch(url, { method: init.method ?? "GET", headers, credentials: "omit", body });
}

/** Send with a fresh token; renew it once and retry if it died in flight or was revoked. */
async function authorizedSend(
  url: string,
  init: { method?: string; body?: unknown } = {},
): Promise<Response> {
  try {
    if (!hasFreshToken()) await refresh();
    let response = await send(url, init);
    if (response.status === 403 && accessToken && (await refresh())) response = await send(url, init);
    if (!response.ok) throw await readError(response);
    return response;
  } finally {
    // Failed or not: a write whose answer was lost may have been applied.
    if (init.method) clearCache();
  }
}

/**
 * GET an API path, authenticated when the browser holds a session.
 *
 * @param path - Path template from the spec, e.g. `/special-events/{id}/leaderboard/`.
 * @param args - Values of the template's `{placeholders}` (`{}` when it has none),
 *   then the query string's.
 * @returns The parsed JSON body.
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiGet<P extends GetPath>(
  path: P,
  ...args: GetArgs<P>
): Promise<GetResponse<P>> {
  const [params, query] = args as [Record<string, string | number> | undefined, Query?];
  const url = buildUrl(path, params, query);
  const response = await authorizedSend(url);
  return (await response.json()) as GetResponse<P>;
}

/**
 * Download a file an API path answers (a CSV export), authenticated like `apiGet`.
 *
 * @param path - A path of the spec that answers a file.
 * @param query - The query string.
 * @returns The file, and the name the API gives it (`Content-Disposition`).
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiDownload(path: GetPath, query: Query = {}): Promise<{ blob: Blob; filename: string | null }> {
  const response = await authorizedSend(buildUrl(path, {}, query));
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? null;
  return { blob: await response.blob(), filename };
}

/**
 * POST a JSON body to an API path (the action needs a session: the API
 * answers 403 to anonymous writes).
 *
 * @param path - Path template from the spec, e.g. `/systems/{id}/interests/`.
 * @param params - Values of the template's `{placeholders}`.
 * @param body - The JSON request body.
 * @returns The parsed JSON body of the answer.
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiPost<P extends PostPath>(
  path: P,
  params: PathParams<P>,
  body: PostBody<P>,
): Promise<PostResponse<P>> {
  const url = buildUrl(path, params as Record<string, string | number>);
  const response = await authorizedSend(url, { method: "POST", body });
  return (await response.json()) as PostResponse<P>;
}

/** A writing HTTP method, as the generated `paths` name them. */
export type WriteMethod = "post" | "put" | "patch" | "delete";

/** Paths that answer a given writing method. */
export type WritePath<M extends WriteMethod> = {
  [P in keyof paths]: paths[P] extends { [K in M]: { responses: unknown } } ? P : never;
}[keyof paths];

type Operation<P extends keyof paths, M extends WriteMethod> = paths[P] extends {
  [K in M]: infer O;
}
  ? O
  : never;

/** JSON body of a write's `200`/`201` answer; `void` for a `204`. */
export type WriteResponse<P extends keyof paths, M extends WriteMethod> =
  Operation<P, M> extends { responses: { 200: infer R } }
    ? JsonOf<R>
    : Operation<P, M> extends { responses: { 201: infer R } }
      ? JsonOf<R>
      : void;

/** JSON request body of a write (`undefined` when it takes none). */
export type WriteBody<P extends keyof paths, M extends WriteMethod> =
  Operation<P, M> extends { requestBody?: { content: { "application/json": infer B } } }
    ? B
    : undefined;

/**
 * Send a write to an API path (needs a session: the API answers 403 to
 * anonymous writes).
 *
 * @param method - "post", "put", "patch" or "delete".
 * @param path - Path template from the spec, e.g. `/games/{slug}/sessions/`.
 * @param params - Values of the template's `{placeholders}`.
 * @param body - The JSON request body, when the operation takes one.
 * @returns The parsed JSON answer, or nothing for a `204`.
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiSend<M extends WriteMethod, P extends WritePath<M>>(
  method: M,
  path: P,
  params: PathParams<P>,
  body?: WriteBody<P, M>,
): Promise<WriteResponse<P, M>> {
  const url = buildUrl(path, params as Record<string, string | number>);
  const response = await authorizedSend(url, { method: method.toUpperCase(), body });
  if (response.status === 204) return undefined as WriteResponse<P, M>;
  return (await response.json()) as WriteResponse<P, M>;
}

/**
 * Upload a file to the media library (`POST /media/`, `multipart/form-data`),
 * the API's only non-JSON body.
 *
 * @param form - `file`, `alt_text` and `is_decorative` (`"true"`).
 * @returns The new media.
 * @throws {ApiError} On a non-2xx answer.
 */
export async function apiUpload(form: FormData): Promise<Schemas["Media"]> {
  const response = await authorizedSend(buildUrl("/media/"), { method: "POST", body: form });
  return (await response.json()) as Schemas["Media"];
}

/**
 * Swap the browser session through a cookie-authenticated auth endpoint (the
 * view-as start and stop): the answer is the new session's access token, its
 * refresh cookie set by the response.
 *
 * @param path - The endpoint, under `/api/v1`.
 * @param withToken - Whether to send the current access token too.
 * @throws {ApiError} When the API refuses.
 */
async function switchSession(path: string, withToken: boolean): Promise<void> {
  if (withToken && !hasFreshToken()) await refresh();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (withToken && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const response = await fetch(`${API_ROOT}${path}`, { method: "POST", headers, credentials: "same-origin" });
  if (!response.ok) throw await readError(response);
  const body = (await response.json()) as Schemas["TokenResponse"];
  accessToken = body.access_token;
  expiresAt = Date.now() + body.expires_in * 1000;
  refused = false;
}

/**
 * View the site as another member (admins only): their session replaces the admin's.
 *
 * @param userId - The member's Discord id.
 * @throws {ApiError} When the API refuses.
 */
export function startViewAs(userId: string): Promise<void> {
  return switchSession(`/auth/view-as/${encodeURIComponent(userId)}/`, true);
}

/**
 * Stop viewing the site as a member: the admin gets a session of their own back.
 *
 * @throws {ApiError} When the API refuses.
 */
export function stopViewAs(): Promise<void> {
  return switchSession("/auth/view-as/stop/", false);
}

/** End the API session (its refresh cookie), whatever the answer. */
export async function apiLogout(): Promise<void> {
  // A refresh refused from here on is the logout's doing.
  sessionOpen = false;
  try {
    await fetch(`${API_ROOT}/auth/logout/`, { method: "POST", credentials: "same-origin" });
  } catch {
    // Offline: the cookie stays, the next page load tells the session is still open.
  }
  resetSession();
}

/** Forget the in-memory token (tests, logout). */
export function resetSession(): void {
  accessToken = null;
  expiresAt = 0;
  pendingRefresh = null;
  sessionOpen = false;
  refused = false;
}
