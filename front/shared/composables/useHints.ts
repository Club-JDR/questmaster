/**
 * The guided-tour hints a member has already seen (`/users/me/hints/`): each
 * first-time suggestion is shown once per account, then never again. Only
 * members have hints; an anonymous visitor sees none. When the list cannot be
 * loaded, no hint is shown: a suggestion is never worth a failed page.
 */

import { reactive } from "vue";

import { apiGet, apiSend } from "../api/client";

export const HINTS = ["first_visit", "first_game", "first_manage", "first_post"] as const;
export type HintName = (typeof HINTS)[number];

interface HintState {
  /** The list is in (or, failing that, given up on: nothing is shown). */
  loaded: boolean;
  available: boolean;
  seen: HintName[];
}

const state = reactive<HintState>({
  loaded: false,
  available: false,
  seen: [],
});
let started: Promise<void> | null = null;

/**
 * Load the caller's seen hints, once per page load.
 *
 * @returns A promise settled once the list is known (or given up on).
 */
export function loadHints(): Promise<void> {
  started ??= (async () => {
    try {
      const { seen } = await apiGet("/users/me/hints/");
      state.seen = seen.filter((hint): hint is HintName => HINTS.includes(hint as HintName));
      state.available = true;
    } catch {
      state.available = false;
    } finally {
      state.loaded = true;
    }
  })();
  return started;
}

/**
 * Whether a hint is still to be suggested: known and not seen yet.
 *
 * @param hint - The hint to check.
 * @returns True when the hint should be offered to the member.
 */
export function isHintPending(hint: HintName): boolean {
  return state.loaded && state.available && !state.seen.includes(hint);
}

/**
 * Record that the member has seen a hint. Optimistic: the hint is hidden at
 * once, even if the save fails (a hint shown once more is the only cost).
 *
 * @param hint - The hint the member has seen or dismissed.
 */
export async function markHintSeen(hint: HintName): Promise<void> {
  if (state.seen.includes(hint)) return;
  state.seen.push(hint);
  try {
    const { seen } = await apiSend("post", "/users/me/hints/{hint}/", { hint });
    state.seen = seen.filter((name): name is HintName => HINTS.includes(name as HintName));
  } catch {
    // The hint stays dismissed for this page load; the server keeps its last state.
  }
}

/** Test helper: forget the loaded hints. */
export function resetHints(): void {
  started = null;
  state.loaded = false;
  state.available = false;
  state.seen = [];
}
