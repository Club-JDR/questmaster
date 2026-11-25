/**
 * Show a write's expected result before its answer: a patch laid over the loaded
 * data, never stored in it, so that a refresh landing meanwhile neither undoes
 * it nor is lost, and taking it back is only forgetting it.
 */

import { computed, readonly, ref, shallowRef, watch, type ComputedRef, type Ref, type ShallowRef } from "vue";

/** "sending": no answer yet; "confirmed": accepted, the data not reloaded yet. */
export type OptimisticState = "idle" | "sending" | "confirmed";

export interface Optimistic<T> {
  /** The loaded data, patched while a write is in flight. */
  data: ComputedRef<T | null>;
  state: Readonly<Ref<OptimisticState>>;
  /** Show `patch` (idempotent: it may meet data that already has the change). */
  begin: (patch: (data: T) => T) => void;
  /** The write was accepted: the patch stays until the data is next reloaded. */
  confirm: () => void;
  /** Back to the loaded data. */
  drop: () => void;
}

/**
 * Lay optimistic patches over loaded data.
 *
 * @param source - The data, replaced (not mutated) by each reload.
 * @returns The patched data and the patch's life cycle.
 */
export function useOptimistic<T>(source: ShallowRef<T | null>): Optimistic<T> {
  const patch = shallowRef<((data: T) => T) | null>(null);
  const state = ref<OptimisticState>("idle");

  const data = computed(() => {
    const loaded = source.value;
    return loaded !== null && patch.value ? patch.value(loaded) : loaded;
  });

  function begin(next: (data: T) => T): void {
    patch.value = next;
    state.value = "sending";
  }
  function confirm(): void {
    if (state.value === "sending") state.value = "confirmed";
  }
  function drop(): void {
    patch.value = null;
    state.value = "idle";
  }

  watch(
    source,
    () => {
      if (state.value === "confirmed") drop();
    },
    { flush: "sync" },
  );

  return { data, state: readonly(state), begin, confirm, drop };
}
