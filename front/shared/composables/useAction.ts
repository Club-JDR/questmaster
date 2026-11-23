/**
 * Run a page's writes one at a time, the pattern every write repeats: a
 * pending state that disables the buttons, a second send ignored, the failure
 * handed to the page.
 */

import { readonly, ref, type Ref } from "vue";

import { logUnexpected } from "../errors";

export interface Action {
  /** Whether a write is running (disables the buttons). */
  busy: Readonly<Ref<boolean>>;
  /**
   * Run a write, unless one is already running.
   *
   * @param task - The write and what follows its success (message, reload,
   *     next page): the action stays busy until all of it is done.
   * @param onError - Words the failure of any part of `task` for the visitor.
   * @returns Whether the task ran and succeeded (false when ignored too).
   */
  run: (
    task: () => Promise<unknown>,
    onError: (error: unknown) => void | Promise<void>,
  ) => Promise<boolean>;
}

/**
 * Track one write action, or several sharing the same buttons.
 *
 * @returns The busy flag and `run`.
 */
export function useAction(): Action {
  const busy = ref(false);

  async function run(
    task: () => Promise<unknown>,
    onError: (error: unknown) => void | Promise<void>,
  ): Promise<boolean> {
    // The disabled button is not enough: a second event may come before the next render.
    if (busy.value) return false;
    busy.value = true;
    try {
      await task();
      return true;
    } catch (error) {
      logUnexpected("Action failed", error);
      await onError(error);
      return false;
    } finally {
      busy.value = false;
    }
  }

  return { busy: readonly(busy), run };
}
