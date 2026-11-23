/**
 * Editing an open or closed announcement on its own page: loads the form's
 * values and options, knows whether something would be lost, and saves what
 * changed in one go (each save updates Discord and the activity log).
 */

import { ref, shallowRef, type Ref } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";

import {
  changedPayload,
  offeredEvents,
  saveError,
  valuesFromGame,
  type GameFormValues,
  type GameWrite,
} from "./gameForm";
import { useUnsavedGuard } from "./unsaved";

export interface EditorOptions {
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  events: Schemas["SpecialEvent"][];
}

/**
 * Track the edition of one announcement.
 *
 * @param slug - The announcement's slug.
 */
export function useGameEditor(slug: Readonly<Ref<string>>) {
  const state = ref<"closed" | "loading" | "open">("closed");
  const values = ref<GameFormValues | null>(null);
  const options = shallowRef<EditorOptions>({ systems: [], vtts: [], events: [] });
  const error = ref("");
  const { busy, run } = useAction();
  const { saved: release, dirty } = useUnsavedGuard(() => values.value);
  let original: GameFormValues | null = null;
  let attempt = 0;

  /** Forget the typed values and go back to reading. */
  function close(): void {
    attempt += 1;
    state.value = "closed";
    values.value = null;
    original = null;
    error.value = "";
    release();
  }

  /**
   * Load the current values and show the fields.
   *
   * @throws What the API calls threw (the page stays in reading mode).
   */
  async function open(): Promise<void> {
    close();
    const current = attempt;
    state.value = "loading";
    try {
      const [game, systems, vtts, events] = await Promise.all([
        apiGet("/games/{slug}/", { slug: slug.value }),
        apiGet("/systems/"),
        apiGet("/vtts/"),
        apiGet("/special-events/"),
      ]);
      if (current !== attempt) return;
      options.value = { systems, vtts, events: offeredEvents(events, game) };
      original = valuesFromGame(game);
      values.value = valuesFromGame(game);
      release();
      state.value = "open";
    } catch (failure) {
      if (current !== attempt) return;
      close();
      throw failure;
    }
  }

  /**
   * Send what changed; the fields stay with the error when it is refused.
   *
   * @returns The announcement's slug (a new name changes it), null when refused.
   */
  async function save(): Promise<string | null> {
    const typed = values.value;
    if (!typed || !original) return null;
    const changes = changedPayload(typed, original);
    let saved = slug.value;
    if (!Object.keys(changes).length) return saved;
    const ok = await run(
      async () => {
        error.value = "";
        // A partial body is accepted; the schema only describes the whole one.
        const game = await apiSend("patch", "/games/{slug}/", { slug: slug.value }, changes as GameWrite);
        saved = game.slug;
      },
      (failure) => {
        error.value = saveError(failure);
      },
    );
    return ok ? saved : null;
  }

  return { state, values, options, error, busy, dirty, open, close, save };
}
