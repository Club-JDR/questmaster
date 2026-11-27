/**
 * Live updates of games: a server-sent events stream (`/api/v1/events/`, the
 * `events` container, `asgi_events.py`) says when a game changed, and the page
 * refreshes through the API as `useAutoRefresh` does (the visitor's switch, `held`
 * and `ready` keep applying). The stream carries signals only, `{game, rev}`: no
 * token, no personal data.
 *
 * While the stream is open the periodic refresh slows down to a safety net; closed
 * or out of reach (no `events`, no Redis), the page polls as before and tries the
 * stream again now and then. Each reconnection refreshes once: what changed
 * meanwhile was not said. A hidden tab, or a stopped refresh, holds no stream.
 */

import { onBeforeUnmount, onMounted, readonly, ref, watch, type Ref } from "vue";

import { useAutoRefresh, type AutoRefresh, type AutoRefreshOptions } from "./useAutoRefresh";

/** One game's changes, or every game's (the lists). */
export type LiveTopic = { game: number } | { list: "games" };

export interface LiveUpdatesOptions extends Omit<AutoRefreshOptions, "everyMs" | "periodic"> {
  /** What to follow; null: nothing yet (the data is loading). */
  topic: () => LiveTopic | null;
  /** The period without the stream. */
  everyMs: number;
  /** The period with it: a safety net. */
  liveEveryMs?: number;
  /** As `useAutoRefresh`'s, knowing whether the stream is open. */
  periodic?: (live: boolean) => boolean;
}

export interface LiveUpdates extends AutoRefresh {
  /** Whether the stream is open. */
  live: Readonly<Ref<boolean>>;
}

const SAFETY_NET_MS = 300_000;
/** About how soon a refused stream is tried again (the server's 503 says 30 s). */
const REOPEN_MS = 30_000;

export const LIVE_EVENTS_PATH = "/api/v1/events/";

/** The stream's address. */
export function liveUrl(topic: LiveTopic): string {
  const query = "game" in topic ? `game=${topic.game}` : `list=${topic.list}`;
  return `${LIVE_EVENTS_PATH}?${query}`;
}

function topicKey(topic: LiveTopic | null): string {
  return topic ? liveUrl(topic) : "";
}

/**
 * Keep data fresh while the component is mounted, as it changes.
 *
 * @param refresh - Reloads the data; whether it could.
 * @param options - What to follow, the periods, and when to wait.
 * @returns The visitor's switch, what the refresh is doing, and whether it is live.
 */
export function useLiveUpdates(
  refresh: () => Promise<boolean>,
  { topic, everyMs, liveEveryMs = SAFETY_NET_MS, periodic = () => true, ...rest }: LiveUpdatesOptions,
): LiveUpdates {
  const live = ref(false);
  const auto = useAutoRefresh(refresh, {
    ...rest,
    everyMs: () => (live.value ? liveEveryMs : everyMs),
    periodic: () => periodic(live.value),
  });
  let source: EventSource | undefined;
  let reopenTimer: ReturnType<typeof setTimeout> | undefined;
  let mounted = false;
  /** Tried before, for this topic: the next opening is a reconnection. */
  let tried = false;
  /** Reopened while `useAutoRefresh` refreshes anyway (tab shown, switch on). */
  let quiet = false;

  function setLive(value: boolean): void {
    if (live.value === value) return;
    live.value = value;
    auto.reschedule();
  }

  function close(): void {
    clearTimeout(reopenTimer);
    source?.close();
    source = undefined;
    setLive(false);
  }

  function open(): void {
    close();
    const followed = topic();
    if (!mounted || !followed || !auto.enabled.value || document.hidden) return;
    if (typeof EventSource === "undefined") return; // polling only
    const stream = new EventSource(liveUrl(followed));
    source = stream;
    stream.onopen = () => {
      const reconnected = tried && !quiet;
      tried = true;
      quiet = false;
      setLive(true);
      if (reconnected) auto.poke();
    };
    stream.onmessage = () => auto.poke();
    stream.onerror = () => {
      setLive(false);
      tried = true;
      quiet = false;
      // Cut: the browser reconnects by itself (the stream's `retry:`). Refused: later.
      if (stream.readyState === EventSource.CLOSED && source === stream) {
        reopenTimer = setTimeout(open, REOPEN_MS * (0.5 + Math.random()));
      }
    };
  }

  function onVisibility(): void {
    if (document.hidden) return close();
    quiet = true;
    open();
  }

  watch(
    () => topicKey(topic()),
    () => {
      tried = false;
      quiet = false;
      open();
    },
  );
  watch(auto.enabled, (on) => {
    if (!on) return close();
    quiet = true;
    open();
  });
  onMounted(() => {
    mounted = true;
    document.addEventListener("visibilitychange", onVisibility);
    open();
  });
  onBeforeUnmount(() => {
    mounted = false;
    document.removeEventListener("visibilitychange", onVisibility);
    close();
  });

  return { ...auto, live: readonly(live) };
}
