/**
 * Forms whose typed values would be lost: leaving the page asks first, in the
 * app's dialog (`UnsavedDialog.vue`) for a page of the app, in the browser's own
 * when the page is closed or reloaded.
 */

import { computed, onBeforeUnmount, ref, shallowReactive, type ComputedRef } from "vue";

interface Guard {
  isDirty: () => boolean;
  /** Take the current values as nothing to lose. */
  release: () => void;
}

const guards = new Set<Guard>();

/** The question, for the dialog that asks it. */
export const leaveQuestion = shallowReactive({ open: false });
let answer: ((leave: boolean) => void) | null = null;

/** Answer the question (no effect when none is asked). */
export function answerLeave(leave: boolean): void {
  const resolve = answer;
  answer = null;
  leaveQuestion.open = false;
  resolve?.(leave);
}

/**
 * Whether the page may be left: asks when a form holds unsaved values. To call
 * before an action that leaves the app's page for good (logout, view-as).
 *
 * @returns True when nothing would be lost, or the visitor accepts it.
 */
export async function mayLeave(): Promise<boolean> {
  if (![...guards].some((guard) => guard.isDirty())) return true;
  answerLeave(false); // a question left open by a previous attempt (browser's Back)
  leaveQuestion.open = true;
  const leave = await new Promise<boolean>((resolve) => (answer = resolve));
  // Accepted: the browser must not ask again.
  if (leave) guards.forEach((guard) => guard.release());
  return leave;
}

// CodeMirror turns CRLF (older texts) into LF, a number input 3 into "3": no edit of the visitor's.
function snapshot(values: unknown): string {
  return JSON.stringify(values, (_key, value: unknown) =>
    typeof value === "string"
      ? value.replace(/\r\n?/g, "\n")
      : typeof value === "number"
        ? String(value)
        : value,
  );
}

/**
 * Ask before leaving the page while the form's values are not the saved ones.
 *
 * @param values - The form's values (read when leaving: plain data).
 * @returns `saved`, to call each time the form is filled or its values are saved;
 *     `dirty`, whether there is something to lose (from reactive values).
 */
export function useUnsavedGuard(values: () => unknown): {
  saved: () => void;
  dirty: ComputedRef<boolean>;
} {
  const reference = ref(snapshot(values()));
  const isDirty = () => snapshot(values()) !== reference.value;
  function release(): void {
    reference.value = snapshot(values());
  }
  const guard: Guard = { isDirty, release };
  guards.add(guard);

  function onBeforeUnload(event: BeforeUnloadEvent): void {
    if (guard.isDirty()) event.preventDefault();
  }
  window.addEventListener("beforeunload", onBeforeUnload);

  onBeforeUnmount(() => {
    guards.delete(guard);
    window.removeEventListener("beforeunload", onBeforeUnload);
  });
  return { saved: release, dirty: computed(isDirty) };
}
