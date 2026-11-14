/**
 * The logged-in user, shared by every component (no store library: one
 * reactive object is enough until a page needs more).
 *
 * Login and logout go through the Jinja routes while both UIs coexist: the
 * Jinja login opens the front's API session too (refresh cookie) and the Jinja
 * logout closes both, so a user never has two diverging sessions. At the
 * cut-over they become `/api/v1/auth/discord/login/` and `POST /auth/logout/`.
 */

import { reactive, readonly } from "vue";

import { apiGet, refresh, type Schemas } from "../api/client";

export const LOGIN_URL = "/login/";
export const LOGOUT_URL = "/logout/";

type Status = "loading" | "anonymous" | "authenticated";

interface SessionState {
  status: Status;
  user: Schemas["User"] | null;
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

/** Test helper: forget the loaded session. */
export function resetSessionState(): void {
  started = null;
  state.status = "loading";
  state.user = null;
}
