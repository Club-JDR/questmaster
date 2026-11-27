<script setup lang="ts">
/**
 * The game lists: every announcement (`/annonces/`, refreshed
 * as games change, or every 10 s without the live updates), a special event's (`/annonces/evenement/<id>/`),
 * "Mes annonces" (as GM) and "Mes parties" (as player). Which one comes from
 * the route's `meta.gameList`; the filters live in the query string.
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useLiveUpdates } from "@shared/composables/useLiveUpdates";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import AutoRefreshSwitch from "../components/AutoRefreshSwitch.vue";
import StaleToast from "../components/StaleToast.vue";
import GameCardGrid from "../components/games/GameCardGrid.vue";
import GameSearchBar from "../components/games/GameSearchBar.vue";
import { apiQuery, filtersToQuery, parseFilters, type GameFilters } from "../games";

const REFRESH_MS = 10_000;

const route = useRoute();
const router = useRouter();
const { session, ready } = useSession();

const kind = computed(() => route.meta.gameList ?? "all");
const eventId = computed(() => (kind.value === "event" ? Number(route.params.id) : undefined));
const filters = computed(() => parseFilters(route.query, kind.value));
const gmOnly = computed(() => kind.value === "gm" && session.user !== null && !session.user.is_gm);
const showDrafts = computed(() => Boolean(session.user?.is_gm || session.user?.is_admin));

const INTROS: Partial<Record<string, string>> = {
  gm: "Les parties pour lesquelles je suis MJ.",
  player: "Les parties pour lesquelles je suis joueur·euse.",
};

/** The search's choices: loaded once, they don't depend on the filters. */
const choices = useResource(async () => {
  // The most played system and VTT feed two quick queries: not worth failing the search for.
  const stats = apiGet("/stats/", {}, { period: "year" }).catch(() => null);
  const [systems, vtts, club] = await Promise.all([apiGet("/systems/"), apiGet("/vtts/"), stats]);
  const top = (rows?: { name: string }[]) => rows?.[0]?.name ?? null;
  return {
    systems,
    vtts,
    topSystem: top(club?.overview.top_systems.all),
    topVtt: top(club?.overview.top_vtts.all),
    gms: club?.gm_leaderboard.map((row) => row.name) ?? [],
  };
}, { key: () => "search-choices" });

const event = useResource(
  async () => (eventId.value ? apiGet("/special-events/{id}/", { id: eventId.value }) : null),
  { immediate: false, key: () => `event ${eventId.value ?? ""}` },
);

const games = useResource(
  async () => {
    await ready; // "Mes ..." lists need the user's id, drafts the token
    return apiGet(
      "/games/",
      {},
      apiQuery(filters.value, {
        kind: kind.value,
        userId: session.user?.id,
        eventId: eventId.value,
      }),
    );
  },
  {
    immediate: false,
    key: () => `games ${kind.value} ${eventId.value ?? ""} ${JSON.stringify(filters.value)}`,
  },
);

const heading = ref<HTMLElement | null>(null);
const pager = ref<HTMLElement | null>(null);
const title = computed(() => {
  if (kind.value === "event" && event.data.value) return `Annonces – ${event.data.value.name}`;
  return route.meta.title ?? "Annonces";
});
watch(eventId, () => void event.load(), { immediate: true });
watch(title, (value) => (document.title = pageTitle(value)), { immediate: true });
watch(
  () => [kind.value, route.fullPath],
  () => {
    if (!gmOnly.value) void games.load();
  },
  { immediate: true },
);
watch(
  () => filters.value.page,
  () => {
    window.scrollTo({ top: 0 });
    // The pager, below the cards, would keep the focus at the end of the new page.
    if (pager.value?.contains(document.activeElement)) heading.value?.focus({ preventScroll: true });
  },
);

/** The event's id is unknown: say so instead of an empty list. */
const eventMissing = computed(() => kind.value === "event" && event.state.value === "not-found");

function search(next: GameFilters): void {
  void router.push({ query: filtersToQuery(next, kind.value) });
}

function pageLink(page: number) {
  return { query: filtersToQuery({ ...filters.value, page }, kind.value) };
}
const pagination = computed(() => {
  const data = games.data.value;
  if (!data || data.pages <= 1) return null;
  return { previous: data.page > 1, next: data.page < data.pages, page: data.page };
});

// Live refresh of the full list (other members register, GMs post); the others, when
// going back to the tab.
const {
  enabled,
  state: refreshState,
  live,
} = useLiveUpdates(games.refresh, {
  topic: () => (kind.value === "all" ? { list: "games" } : null),
  everyMs: REFRESH_MS,
  periodic: () => kind.value === "all",
  ready: () => games.state.value === "ready",
});
</script>

<template>
  <div>
    <h1 ref="heading" tabindex="-1" class="text-center font-black text-2xl my-4">
      <i class="ph ph-megaphone" aria-hidden="true"></i> {{ title }}
    </h1>

    <div v-if="INTROS[kind]" role="note" class="alert alert-info mb-3">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>{{ INTROS[kind] }}</span>
    </div>

    <div v-if="gmOnly" role="alert" class="alert alert-warning">
      <i class="ph ph-warning" aria-hidden="true"></i>
      <span>Cette page est réservée aux MJ.</span>
    </div>
    <div v-else-if="eventMissing" role="alert" class="alert alert-warning">
      <i class="ph ph-warning" aria-hidden="true"></i>
      <span
        >L'événement demandé n'existe pas.
        <RouterLink to="/annonces/" class="link font-semibold">Voir toutes les annonces</RouterLink
        >.</span
      >
    </div>

    <template v-else>
      <GameSearchBar
        :kind="kind"
        :filters="filters"
        :systems="choices.data.value?.systems ?? []"
        :vtts="choices.data.value?.vtts ?? []"
        :show-drafts="showDrafts"
        :top-system="choices.data.value?.topSystem"
        :top-vtt="choices.data.value?.topVtt"
        :gms="choices.data.value?.gms"
        @search="search"
      />

      <AutoRefreshSwitch
        v-if="kind === 'all'"
        v-model="enabled"
        class="mt-1"
        :state="refreshState"
        :every-ms="REFRESH_MS"
        :live="live"
      />
      <LoadStatus
        v-if="games.state.value === 'failed' || games.state.value === 'not-found'"
        state="failed"
        failed="Impossible de charger les annonces."
      />
      <div
        v-else-if="games.data.value && games.data.value.items.length === 0"
        role="alert"
        class="alert alert-warning mt-4"
      >
        <i class="ph ph-warning" aria-hidden="true"></i>
        <span>Aucune annonce correspondant aux filtres sélectionnés !</span>
      </div>
      <GameCardGrid v-else :games="games.state.value === 'ready' ? games.data.value!.items : null" />

      <nav
        v-if="pagination"
        ref="pager"
        aria-label="Pages d'annonces"
        class="flex justify-center mt-6"
      >
        <div class="join">
          <RouterLink
            v-if="pagination.previous"
            class="join-item btn btn-sm"
            :to="pageLink(pagination.page - 1)"
          >
            <i class="ph ph-caret-left" aria-hidden="true"></i> Précédentes
          </RouterLink>
          <span v-else class="join-item btn btn-sm btn-disabled" aria-disabled="true">
            <i class="ph ph-caret-left" aria-hidden="true"></i> Précédentes
          </span>
          <RouterLink
            v-if="pagination.next"
            class="join-item btn btn-sm"
            :to="pageLink(pagination.page + 1)"
          >
            Suivantes <i class="ph ph-caret-right" aria-hidden="true"></i>
          </RouterLink>
          <span v-else class="join-item btn btn-sm btn-disabled" aria-disabled="true">
            Suivantes <i class="ph ph-caret-right" aria-hidden="true"></i>
          </span>
        </div>
      </nav>
    </template>

    <StaleToast :stale="refreshState === 'failing' || games.stale.value" />
  </div>
</template>
