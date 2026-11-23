/**
 * The logged-in user, shared by every component (no store library: one
 * reactive object is enough until a page needs more).
 *
 * Login is a navigation to the API's server-side Discord login, which comes back
 * to the page it left with the refresh cookie set (or `?auth_error=<code>`, see
 * `front/qm/authError.ts`). Logout is `POST /auth/logout/`.
 *
 * An admin's view-as swaps the API session: the page is then reloaded from the
 * dashboard, in every tab, so that nothing loaded as the previous user stays on screen.
 */

import { reactive, readonly } from "vue";

import {
  apiGet,
  apiLogout,
  refresh,
  setSessionLostListener,
  startViewAs,
  stopViewAs,
  type Schemas,
} from "../api/client";

/** Where a logout lands: the game list is public. */
const AFTER_LOGOUT = "/annonces/";

/**
 * The Discord login's URL.
 *
 * @param next - Local path to come back to once logged in (`route.fullPath`).
 * @returns The URL to navigate to (a full load, not a router link).
 */
export function loginUrl(next: string): string {
  return `/api/v1/auth/discord/login/?next=${encodeURIComponent(next)}`;
}

type Status = "loading" | "anonymous" | "authenticated";

interface SessionState {
  status: Status;
  user: Schemas["CurrentUser"] | null;
}

const state = reactive<SessionState>({ status: "loading", user: null });
let started: Promise<void> | null = null;

/** Why a session ended: refused by the API, logged out or swapped (view-as) in another tab. */
export type SessionEnd = "lost" | "logout" | "swap";

const CHANNEL = "qm-session";
const listeners = new Set<(reason: SessionEnd) => void>();
let channel: BroadcastChannel | null = null;

function end(reason: SessionEnd): void {
  if (state.status !== "authenticated") return;
  state.user = null;
  state.status = "anonymous";
  listeners.forEach((listener) => listener(reason));
}

/** Hear the API's refusals and the other tabs (old browsers have no channel: they wait). */
function listen(): void {
  setSessionLostListener(() => end("lost"));
  if (channel || typeof BroadcastChannel === "undefined") return;
  channel = new BroadcastChannel(CHANNEL);
  channel.addEventListener("message", (event) => {
    const { data } = event as MessageEvent;
    if (data === "logout" || data === "swap") end(data);
  });
}

/** Tell the other tabs: they share the cookie. */
function tell(reason: "logout" | "swap"): void {
  channel?.postMessage(reason);
}

/**
 * Be told when the session ends while the page is open (not by its own logout,
 * which leaves the page). The session state is already reset.
 *
 * @param listener - Receives the reason.
 * @returns Stops listening.
 */
export function onSessionEnd(listener: (reason: SessionEnd) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

async function load(): Promise<void> {
  try {
    if (await refresh()) {
      state.user = await apiGet("/users/me/");
      state.status = "authenticated";
      return;
    }
  } catch {
    // Network or API failure: behave as logged out, pages show their own errors.
  }
  state.user = null;
  state.status = "anonymous";
}

/**
 * The session, loaded once per page load.
 *
 * @returns The read-only session state and a promise settled once it is known.
 */
export function useSession() {
  if (!started) {
    listen();
    started = load();
  }
  return { session: readonly(state), ready: started };
}

/** Where a session swap lands (a full load: every page state is the previous user's). */
export const AFTER_SWAP = "/";

/**
 * View the site as another member (admins only), then reload from the dashboard.
 *
 * @param userId - The member's Discord id.
 * @throws {ApiError} When the API refuses (nothing changed).
 */
export async function viewAs(userId: string): Promise<void> {
  await startViewAs(userId);
  tell("swap");
  window.location.assign(AFTER_SWAP);
}

/**
 * Stop viewing the site as a member, then reload from the dashboard.
 *
 * @throws {ApiError} When the API refuses.
 */
export async function stopViewing(): Promise<void> {
  await stopViewAs();
  tell("swap");
  window.location.assign(AFTER_SWAP);
}

/**
 * Log out, here and in the other tabs, then load the game list: every page state
 * is the member's. If the API could not be reached, that page shows the member
 * still logged in.
 */
export async function logout(): Promise<void> {
  await apiLogout();
  tell("logout");
  window.location.assign(AFTER_LOGOUT);
}

/** Test helper: forget the loaded session. */
export function resetSessionState(): void {
  started = null;
  channel?.close();
  channel = null;
  state.status = "loading";
  state.user = null;
}
