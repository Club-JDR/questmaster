/**
 * Refresh a page's data in the background: while the tab is shown, less and less
 * often while it fails, never under the visitor's hands, and stoppable by them
 * (WCAG 2.2.2). Going back to the tab refreshes at once.
 */

import { onBeforeUnmount, onMounted, readonly, ref, watch, type Ref } from "vue";

/** "held": put off while the visitor is on the data. */
export type AutoRefreshState = "on" | "off" | "held" | "failing";

export interface AutoRefresh {
  /** The visitor's switch. */
  enabled: Ref<boolean>;
  state: Readonly<Ref<AutoRefreshState>>;
}

export interface AutoRefreshOptions {
  everyMs: number;
  /** Whether a change now would move what the visitor is pointing at. */
  held?: () => boolean;
  /** Whether there is data to refresh (a first load still running has priority). */
  ready?: () => boolean;
}

/** Longest wait between failing refreshes, in regular periods. */
const MAX_BACKOFF = 8;
/** How soon a refresh put off is tried again. */
const HELD_RETRY_MS = 1_000;

/**
 * Keep data fresh while the component is mounted.
 *
 * @param refresh - Reloads the data; whether it could.
 * @param options - The period, and when to wait.
 * @returns The visitor's switch and what the refresh is doing.
 */
export function useAutoRefresh(
  refresh: () => Promise<boolean>,
  { everyMs, held = () => false, ready = () => true }: AutoRefreshOptions,
): AutoRefresh {
  const enabled = ref(true);
  const state = ref<AutoRefreshState>("on");
  let timer: ReturnType<typeof setTimeout> | undefined;
  let failures = 0;
  let running = false;
  let mounted = false;

  function schedule(delay: number): void {
    clearTimeout(timer);
    if (mounted && enabled.value && !document.hidden) timer = setTimeout(() => void tick(), delay);
  }

  async function tick(): Promise<void> {
    if (running) return;
    if (!ready()) return schedule(everyMs);
    if (held()) {
      if (state.value === "on") state.value = "held";
      return schedule(HELD_RETRY_MS);
    }
    running = true;
    const ok = await refresh().catch(() => false);
    running = false;
    // Not ready any more: the page loads something else, which replaced this refresh.
    if (ready()) failures = ok ? 0 : failures + 1;
    if (enabled.value) state.value = failures ? "failing" : "on";
    schedule(everyMs * Math.min(2 ** failures, MAX_BACKOFF));
  }

  function onVisibility(): void {
    if (document.hidden) clearTimeout(timer);
    else if (enabled.value) void tick();
  }

  watch(enabled, (on) => {
    if (on) {
      state.value = "on";
      void tick();
    } else {
      clearTimeout(timer);
      state.value = "off";
    }
  });
  onMounted(() => {
    mounted = true;
    document.addEventListener("visibilitychange", onVisibility);
    schedule(everyMs);
  });
  onBeforeUnmount(() => {
    mounted = false;
    clearTimeout(timer);
    document.removeEventListener("visibilitychange", onVisibility);
  });

  return { enabled, state: readonly(state) };
}
