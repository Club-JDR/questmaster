/**
 * Refresh a page's data in the background: while the tab is shown, less and less
 * often while it fails, never under the visitor's hands, and stoppable by them
 * (WCAG 2.2.2; their choice is kept for every page). Going back to the tab refreshes
 * at once.
 */

import { onBeforeUnmount, onMounted, readonly, ref, watch, type Ref } from "vue";

/** "held": put off while the visitor is on the data. */
export type AutoRefreshState = "on" | "off" | "held" | "failing";

export interface AutoRefresh {
  /** The visitor's switch. */
  enabled: Ref<boolean>;
  state: Readonly<Ref<AutoRefreshState>>;
  /**
   * Something changed (a live update): refresh as soon as allowed, after the one
   * running if any. Ignored while stopped or in a hidden tab (shown again, it refreshes).
   */
  poke: () => void;
  /** The period changed: wait the new one from now. */
  reschedule: () => void;
}

export interface AutoRefreshOptions {
  /** The period, which may change (`reschedule` applies it at once). */
  everyMs: number | (() => number);
  /** False: only when going back to the tab, which the switch does not stop. */
  periodic?: () => boolean;
  /** Whether a change now would move what the visitor is pointing at. */
  held?: () => boolean;
  /** Whether there is data to refresh (a first load still running has priority). */
  ready?: () => boolean;
}

/** Longest wait between failing refreshes, in regular periods. */
const MAX_BACKOFF = 8;
/** How soon a refresh put off is tried again. */
const HELD_RETRY_MS = 1_000;

const STORAGE_KEY = "qm_auto_refresh";

function readChoice(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== "off";
  } catch {
    return true; // storage blocked
  }
}

function writeChoice(on: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  } catch {
    // Storage blocked: the choice lasts as long as the page.
  }
}

/**
 * Keep data fresh while the component is mounted.
 *
 * @param refresh - Reloads the data; whether it could.
 * @param options - The period, and when to wait.
 * @returns The visitor's switch and what the refresh is doing.
 */
export function useAutoRefresh(
  refresh: () => Promise<boolean>,
  { everyMs, periodic = () => true, held = () => false, ready = () => true }: AutoRefreshOptions,
): AutoRefresh {
  const enabled = ref(readChoice());
  const state = ref<AutoRefreshState>(enabled.value ? "on" : "off");
  let timer: ReturnType<typeof setTimeout> | undefined;
  let failures = 0;
  let running = false;
  let due = false; // back on the tab, not refreshed yet
  let again = false; // poked during a refresh
  let mounted = false;

  const period = (): number => (typeof everyMs === "number" ? everyMs : everyMs());

  function allowed(): boolean {
    return enabled.value || !periodic();
  }

  function currentState(): AutoRefreshState {
    if (failures) return "failing";
    return enabled.value ? "on" : "off";
  }

  function schedule(delay: number): void {
    clearTimeout(timer);
    if (mounted && allowed() && !document.hidden) timer = setTimeout(() => void tick(), delay);
  }

  function backoff(): number {
    return period() * Math.min(2 ** failures, MAX_BACKOFF);
  }

  /** How long to put the refresh off, or null to run it now. */
  function postpone(): number | null {
    if (!periodic() && !due && !failures) return period();
    if (!ready()) return period();
    if (!held()) return null;
    if (state.value === "on") state.value = "held";
    return HELD_RETRY_MS;
  }

  function settle(ok: boolean): void {
    // Not ready any more: the page loads something else, which replaced this refresh.
    if (ready()) failures = ok ? 0 : failures + 1;
    // Switched off, a refresh may still run (back on the tab): the switch stays "off".
    if (allowed()) state.value = currentState();
  }

  async function tick(): Promise<void> {
    if (running) return;
    const wait = postpone();
    if (wait !== null) return schedule(wait);
    running = true;
    due = false;
    const ok = await refresh().catch(() => false);
    running = false;
    settle(ok);
    if (!again) return schedule(backoff());
    again = false;
    due = true;
    schedule(0);
  }

  function poke(): void {
    if (!mounted || !enabled.value || document.hidden) return;
    if (running) {
      again = true;
      return;
    }
    due = true;
    clearTimeout(timer);
    void tick();
  }

  function reschedule(): void {
    if (!running) schedule(backoff());
  }

  function onVisibility(): void {
    if (document.hidden) return clearTimeout(timer);
    if (!allowed()) return;
    due = true;
    void tick();
  }

  watch(enabled, (on) => {
    writeChoice(on);
    if (on) {
      state.value = "on";
      due = true;
      void tick();
    } else {
      clearTimeout(timer);
      state.value = "off";
    }
  });
  onMounted(() => {
    mounted = true;
    document.addEventListener("visibilitychange", onVisibility);
    schedule(period());
  });
  onBeforeUnmount(() => {
    mounted = false;
    clearTimeout(timer);
    document.removeEventListener("visibilitychange", onVisibility);
  });

  return { enabled, state: readonly(state), poke, reschedule };
}
