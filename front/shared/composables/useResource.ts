/**
 * Load a page's data and track the request's state, the pattern every page
 * repeats: loading, ready, not found (an API 404), forbidden (an API 403), or failed.
 */

import { ref, shallowRef, type Ref, type ShallowRef } from "vue";

import { ApiError } from "../api/client";
import { logUnexpected } from "../errors";
import { dropCached, loadCached, readCache, shareLoad } from "../resourceCache";

export type LoadState = "loading" | "ready" | "not-found" | "forbidden" | "failed";

/** Whether a load ended without data: missing, refused or failed. */
export function isLoadError(state: LoadState): boolean {
  return state === "not-found" || state === "forbidden" || state === "failed";
}

function failureState(error: unknown): LoadState {
  if (!(error instanceof ApiError)) return "failed";
  if (error.status === 404) return "not-found";
  return error.status === 403 ? "forbidden" : "failed";
}

export interface Resource<T> {
  data: ShallowRef<T | null>;
  state: Ref<LoadState>;
  /** The data shown comes from the cache and could not be reloaded. */
  stale: Ref<boolean>;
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
 * @param options - `immediate: false` to wait for the first `load()`; `key`, for data
 *   shown again for a few minutes while it reloads (never a form's): names what the
 *   loader would fetch now, so it holds everything the loader reads but the session.
 * @returns The data, the state and `load`.
 */
export function useResource<T>(
  loader: () => Promise<T>,
  { immediate = true, key }: { immediate?: boolean; key?: () => string } = {},
): Resource<T> {
  const data = shallowRef<T | null>(null);
  const state = ref<LoadState>("loading");
  const stale = ref(false);
  let latest = 0;

  async function load(): Promise<void> {
    const call = ++latest;
    const cacheKey = key?.();
    const hit = cacheKey === undefined ? null : readCache<T>(cacheKey);
    stale.value = false;
    if (hit) {
      data.value = hit.data;
      state.value = "ready";
      if (hit.fresh) return;
    } else {
      state.value = "loading";
    }
    try {
      const result = await (cacheKey === undefined ? loader() : shareLoad(cacheKey, loader));
      if (call !== latest) return;
      data.value = result;
      state.value = "ready";
    } catch (error) {
      logUnexpected("Load failed", error);
      const refused = error instanceof ApiError && (error.status === 404 || error.status === 403);
      if (refused && cacheKey !== undefined) dropCached(cacheKey);
      if (call !== latest) return;
      if (hit && !refused) {
        stale.value = true;
        return;
      }
      data.value = null;
      state.value = failureState(error);
    }
  }

  async function refresh(): Promise<boolean> {
    const call = ++latest;
    const cacheKey = key?.();
    try {
      // Never a load already running: it may have started before a write.
      const result = await (cacheKey === undefined ? loader() : loadCached(cacheKey, loader));
      if (call !== latest) return false;
      data.value = result;
      state.value = "ready";
      stale.value = false;
      return true;
    } catch (error) {
      logUnexpected("Refresh failed", error);
      return false;
    }
  }

  if (immediate) void load();
  return { data, state, stale, load, refresh };
}
