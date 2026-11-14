/**
 * Load a page's data and track the request's state, the pattern every page
 * repeats: loading, ready, not found (an API 404), or failed.
 */

import { ref, shallowRef, type Ref, type ShallowRef } from "vue";

import { ApiError } from "../api/client";

export type LoadState = "loading" | "ready" | "not-found" | "failed";

export interface Resource<T> {
  data: ShallowRef<T | null>;
  state: Ref<LoadState>;
  /** Run the loader again (after a write, or when the route changes). */
  load: () => Promise<void>;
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
      if (call !== latest) return;
      data.value = null;
      state.value = error instanceof ApiError && error.status === 404 ? "not-found" : "failed";
    }
  }

  if (immediate) void load();
  return { data, state, load };
}
