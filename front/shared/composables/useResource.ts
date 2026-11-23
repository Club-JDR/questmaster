/**
 * Load a page's data and track the request's state, the pattern every page
 * repeats: loading, ready, not found (an API 404), or failed.
 */

import { ref, shallowRef, type Ref, type ShallowRef } from "vue";

import { ApiError } from "../api/client";
import { logUnexpected } from "../errors";

export type LoadState = "loading" | "ready" | "not-found" | "failed";

export interface Resource<T> {
  data: ShallowRef<T | null>;
  state: Ref<LoadState>;
  /** Run the loader again (after a write, or when the route changes). */
  load: () => Promise<void>;
  /**
   * Run the loader again in the background (polling): the state stays as it
   * is and a failure keeps the current data.
   *
   * @returns Whether the data could be refreshed (false when superseded too).
   */
  refresh: () => Promise<boolean>;
}

/**
 * Track a loader's result.
 *
 * Only the latest call counts: an answer arriving after a newer `load()`
 * started (fast route changes) is dropped.
 *
 * @param loader - Fetches the data (usually one or more `apiGet`).
 * @param options - `immediate: false` to wait for the first `load()`.
 * @returns The data, the state and `load`.
 */
export function useResource<T>(
  loader: () => Promise<T>,
  { immediate = true }: { immediate?: boolean } = {},
): Resource<T> {
  const data = shallowRef<T | null>(null);
  const state = ref<LoadState>("loading");
  let latest = 0;

  async function load(): Promise<void> {
    const call = ++latest;
    state.value = "loading";
    try {
      const result = await loader();
      if (call !== latest) return;
      data.value = result;
      state.value = "ready";
    } catch (error) {
      logUnexpected("Load failed", error);
      if (call !== latest) return;
      data.value = null;
      state.value = error instanceof ApiError && error.status === 404 ? "not-found" : "failed";
    }
  }

  async function refresh(): Promise<boolean> {
    const call = ++latest;
    try {
      const result = await loader();
      if (call !== latest) return false;
      data.value = result;
      state.value = "ready";
      return true;
    } catch (error) {
      logUnexpected("Refresh failed", error);
      return false;
    }
  }

  if (immediate) void load();
  return { data, state, load, refresh };
}
