/**
 * The logged-in user, shared by every component (no store library: one
 * reactive object is enough until a page needs more).
 *
 * Login is a navigation to the API's server-side Discord login, which comes back
 * to the page it left with the refresh cookie set (or `?auth_error=<code>`, see
 * `front/qm/authError.ts`). Logout is `POST /auth/logout/`.
 *
 * An admin's view-as swaps the API session: the page is then reloaded from the
 * dashboard, so that nothing loaded as the previous user stays on screen.
 */

import { reactive, readonly } from "vue";

import { apiGet, apiLogout, refresh, startViewAs, stopViewAs, type Schemas } from "../api/client";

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
  started ??= load();
  return { session: readonly(state), ready: started };
}

/** Where a session swap lands (a full load: every page state is the previous user's). */
const AFTER_SWAP = "/";

/**
 * View the site as another member (admins only), then reload from the dashboard.
 *
 * @param userId - The member's Discord id.
 * @throws {ApiError} When the API refuses (nothing changed).
 */
export async function viewAs(userId: string): Promise<void> {
  await startViewAs(userId);
  window.location.assign(AFTER_SWAP);
}

/**
 * Stop viewing the site as a member, then reload from the dashboard.
 *
 * @throws {ApiError} When the API refuses.
 */
export async function stopViewing(): Promise<void> {
  await stopViewAs();
  window.location.assign(AFTER_SWAP);
}

/**
 * Log out, then load the game list: every page state is the member's. If the API
 * could not be reached, that page shows the member still logged in.
 */
export async function logout(): Promise<void> {
  await apiLogout();
  window.location.assign(AFTER_LOGOUT);
}

/** Test helper: forget the loaded session. */
export function resetSessionState(): void {
  started = null;
  state.status = "loading";
  state.user = null;
}
