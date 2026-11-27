/**
 * What the game search offers beyond its fixed values: the systems, VTTs and
 * events by name, the GMs, the club's most played system and most used VTT.
 * Shared by the list (`GamesPage`) and the header's search (`PowerBar`).
 */

import { computed } from "vue";

import { apiGet } from "@shared/api/client";
import { useResource } from "@shared/composables/useResource";

/**
 * Load the search's choices (cached: they don't depend on the filters).
 *
 * @param immediate - Load at once (else on the first `load()`, e.g. when the header's search opens).
 * @returns The resource.
 */
export function useSearchChoices(immediate = true) {
  return useResource(
    async () => {
      // The most played system and VTT feed two quick queries: not worth failing the search for.
      const stats = apiGet("/stats/", {}, { period: "year" }).catch(() => null);
      const [systems, vtts, events, club] = await Promise.all([
        apiGet("/systems/"),
        apiGet("/vtts/"),
        apiGet("/special-events/"),
        stats,
      ]);
      const top = (rows?: { name: string }[]) => rows?.[0]?.name ?? null;
      return {
        systems,
        vtts,
        events,
        topSystem: top(club?.overview.top_systems.all),
        topVtt: top(club?.overview.top_vtts.all),
        gms: club?.gm_leaderboard.map((row) => row.name) ?? [],
      };
    },
    { immediate, key: () => "search-choices" },
  );
}

/**
 * The special events, and the ones running now (the banner, the quick queries).
 *
 * @returns The resource and the active events.
 */
export function useSpecialEvents() {
  const events = useResource(() => apiGet("/special-events/"), { key: () => "special-events" });
  const active = computed(() => (events.data.value ?? []).filter((event) => event.active));
  return { events, active };
}
