/**
 * A game page's data, and loading it ahead: its code and its data, when a link to it
 * is focused or pointed at. Opening the page then finds both (`@shared/resourceCache`).
 */

import { getCurrentScope, onScopeDispose } from "vue";

import { apiGet, type Schemas } from "@shared/api/client";
import { readCache, shareLoad } from "@shared/resourceCache";

/** A pointer passing over links asks for nothing. */
export const HOVER_MS = 100;

/** The game page's cache key. */
export function gameKey(slug: string): string {
  return `game ${slug}`;
}

/** Fetch what the game page shows. */
export function loadGame(slug: string): Promise<Schemas["GamePage"]> {
  return apiGet("/games/{slug}/page/", { slug });
}

function savesData(): boolean {
  const { connection } = navigator as Navigator & { connection?: { saveData?: boolean } };
  return connection?.saveData === true;
}

/** Load a game page ahead. A failure is left for the page itself to meet. */
function prefetch(slug: string): void {
  if (savesData()) return;
  import("./pages/GamePage.vue").catch(() => undefined);
  const key = gameKey(slug);
  if (!readCache(key)?.fresh) shareLoad(key, () => loadGame(slug)).catch(() => undefined);
}

/**
 * What a link to a game listens to (`v-on`) to load its page ahead.
 *
 * @returns The listeners of a game's link.
 */
export function useGamePrefetch() {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const cancel = (): void => clearTimeout(timer);
  if (getCurrentScope()) onScopeDispose(cancel);

  return (slug: string) => ({
    pointerenter(event: PointerEvent): void {
      if (event.pointerType !== "mouse") return; // a touch opens the page by itself
      cancel();
      timer = setTimeout(() => prefetch(slug), HOVER_MS);
    },
    pointerleave: cancel,
    focus(event: FocusEvent): void {
      // Not a click's focus.
      if ((event.target as HTMLElement).matches(":focus-visible")) prefetch(slug);
    },
  });
}
