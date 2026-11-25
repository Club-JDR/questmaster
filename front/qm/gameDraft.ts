/**
 * What was typed in the game form and not saved, kept in this browser for a few days
 * (a closed tab, a lost session, a crash). A convenience: without storage, the form
 * works as well. Offered on the next visit of the same form, never put back by itself.
 */

import { onBeforeUnmount, ref, shallowRef, watch, type Ref, type ShallowRef } from "vue";

import type { GameFormMode, GameFormValues } from "./gameForm";

const PREFIX = "qm_game_draft:";
export const DRAFT_MAX_AGE_MS = 7 * 24 * 60 * 60_000;
export const DRAFT_DELAY_MS = 1_000;

export interface GameDraft {
  savedAt: number;
  /** The form's values before anything was typed. */
  base: GameFormValues;
  values: GameFormValues;
}

// The member logged out (maybe from another tab): nothing of theirs is written any more.
let closed = false;

/** Where a member's unsaved form is kept. */
export function draftKey(userId: string, mode: GameFormMode, slug: string): string {
  return `${PREFIX}${userId}:${mode}:${slug}`;
}

/** Whether a stored form has today's fields (a release may have changed them). */
function fits(stored: unknown, model: GameFormValues): stored is GameFormValues {
  if (typeof stored !== "object" || stored === null) return false;
  const values = stored as Record<string, unknown>;
  return (Object.keys(model) as (keyof GameFormValues)[]).every(
    (key) =>
      // An emptied number field holds text.
      (typeof values[key] === typeof model[key] || (typeof model[key] === "number" && values[key] === "")) && Array.isArray(values[key]) === Array.isArray(model[key]),
  );
}

function read(key: string, model: GameFormValues): GameDraft | null {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return null;
    const draft = JSON.parse(raw) as GameDraft;
    if (
      Date.now() - draft.savedAt < DRAFT_MAX_AGE_MS &&
      fits(draft.values, model) &&
      fits(draft.base, model)
    )
      return draft;
  } catch {
    // Storage blocked, or not ours to read: no draft.
  }
  drop(key);
  return null;
}

function write(key: string, draft: GameDraft): void {
  if (closed) return;
  try {
    localStorage.setItem(key, JSON.stringify(draft));
  } catch {
    // Storage blocked or full.
  }
}

function drop(key: string): void {
  try {
    localStorage.removeItem(key);
  } catch {
    // Storage blocked: nothing was kept.
  }
}

function draftKeys(): string[] {
  return Array.from({ length: localStorage.length }, (_, index) => localStorage.key(index)).filter(
    (key): key is string => key !== null && key.startsWith(PREFIX),
  );
}

/** Forget the expired forms, whichever page they are from. */
function dropExpired(): void {
  try {
    for (const key of draftKeys()) {
      const { savedAt } = JSON.parse(localStorage.getItem(key) ?? "{}") as Partial<GameDraft>;
      if (!savedAt || Date.now() - savedAt >= DRAFT_MAX_AGE_MS) drop(key);
    }
  } catch {
    // Storage blocked, or unreadable: dropped when its form is opened.
  }
}

/** Forget every unsaved form and keep none until the next page load (logout: the computer may be shared). */
export function closeDrafts(): void {
  closed = true;
  try {
    draftKeys().forEach(drop);
  } catch {
    // Storage blocked: nothing was kept.
  }
}

/** Test helper: keep forms again. */
export function reopenDrafts(): void {
  closed = false;
}

export interface GameDrafting {
  /** A form found from an earlier visit, until the visitor decides. */
  found: ShallowRef<GameDraft | null>;
  /** The form is filled: look for an earlier one, then keep what is typed. */
  start: (key: string | null, base: GameFormValues) => void;
  /** Put the found form back, or forget it. */
  decide: (restore: boolean) => void;
}

/**
 * Keep a game form's unsaved values. Nothing is written while a form found is
 * undecided: it would be lost.
 *
 * @param values - The form's values.
 * @param dirty - Whether they are unsaved (`useUnsavedGuard`): no longer so, once saved or
 *     given up, the kept ones are forgotten.
 */
export function useGameDraft(
  values: Ref<GameFormValues | null>,
  dirty: Readonly<Ref<boolean>>,
): GameDrafting {
  const found = shallowRef<GameDraft | null>(null);
  const key = ref<string | null>(null);
  let base: GameFormValues | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function keep(): void {
    clearTimeout(timer);
    timer = undefined;
    if (!key.value || !base || found.value || !values.value || !dirty.value) return;
    write(key.value, { savedAt: Date.now(), base, values: values.value });
  }

  function start(next: string | null, filled: GameFormValues): void {
    clearTimeout(timer);
    dropExpired();
    key.value = next;
    base = structuredClone(filled);
    found.value = next === null ? null : read(next, filled);
  }

  function decide(restore: boolean): void {
    const draft = found.value;
    if (!draft) return;
    found.value = null;
    if (restore) values.value = structuredClone(draft.values);
    else if (key.value) drop(key.value);
  }

  watch(
    values,
    () => {
      if (!dirty.value || timer !== undefined) return;
      timer = setTimeout(keep, DRAFT_DELAY_MS);
    },
    { deep: true },
  );
  // At once: saved or given up, the page is about to be left.
  watch(
    dirty,
    (unsaved, before) => {
      if (unsaved || !before || found.value || !key.value) return;
      clearTimeout(timer);
      timer = undefined;
      drop(key.value);
    },
    { flush: "sync" },
  );

  window.addEventListener("pagehide", keep);
  onBeforeUnmount(() => {
    clearTimeout(timer);
    window.removeEventListener("pagehide", keep);
  });

  return { found, start, decide };
}
