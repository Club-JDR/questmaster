/**
 * Where a navigation leaves the page: at the top, or, going back, where it was,
 * once its content is tall enough to scroll there.
 */

import type { RouterScrollBehavior } from "vue-router";

/** Longest wait for the content (then as far down as it goes). */
const WAIT_MS = 2_000;
const CHECK_MS = 50;
/** The visitor moving meanwhile: the place is theirs to choose. */
const TAKEN_OVER = ["wheel", "touchstart", "keydown", "pointerdown"] as const;

/**
 * Wait until the page can be scrolled to a position.
 *
 * @param top - The position.
 * @param current - Whether the page waited for is still the one shown.
 * @returns Whether to scroll (false when left, or scrolled by the visitor).
 */
export function waitForHeight(top: number, current: () => boolean): Promise<boolean> {
  let resolve: (scroll: boolean) => void;
  const promise = new Promise<boolean>((settle) => (resolve = settle));
  const deadline = Date.now() + WAIT_MS;

  function done(scroll: boolean): void {
    clearInterval(timer);
    for (const type of TAKEN_OVER) window.removeEventListener(type, takenOver, true);
    resolve(scroll);
  }
  function takenOver(): void {
    done(false);
  }
  function check(): void {
    if (!current()) done(false);
    else if (document.documentElement.scrollHeight >= top + window.innerHeight || Date.now() > deadline) done(true);
  }
  const timer = setInterval(check, CHECK_MS);
  for (const type of TAKEN_OVER) window.addEventListener(type, takenOver, true);
  check();
  return promise;
}

/**
 * The router's scroll behaviour.
 *
 * @param currentPath - The full path of the page shown.
 * @returns What `createRouter` takes.
 */
export function makeScrollBehavior(currentPath: () => string): RouterScrollBehavior {
  return async (to, from, saved) => {
    if (saved) {
      return (await waitForHeight(saved.top, () => currentPath() === to.fullPath)) ? saved : false;
    }
    // Filters, the edition: the visitor stays where they are.
    return to.path === from.path ? false : { top: 0 };
  };
}
