<script setup lang="ts">
/**
 * The game list (`/annonces/`), refreshed as games change (every 10 s without
 * the live updates). Every filter lives in the query string, the viewer's own
 * games (`?mine=`) and an event's (`?event=`) included. Its guided tour: its
 * button, `?visite=1` and the help centre.
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import { useLiveUpdates } from "@shared/composables/useLiveUpdates";
import { isLoadError, useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import AutoRefreshSwitch from "../components/AutoRefreshSwitch.vue";
import StaleToast from "../components/StaleToast.vue";
import GameCardGrid from "../components/games/GameCardGrid.vue";
import GameSearchBar from "../components/games/GameSearchBar.vue";
import { apiQuery, filtersToQuery, parseFilters, type GameFilters, type SearchViewer } from "../games";
import { useSearchChoices } from "../searchChoices";
import { GAMES_TOUR } from "../tours";

const REFRESH_MS = 10_000;

const route = useRoute();
const router = useRouter();
const { session, ready } = useSession();

const filters = computed(() => parseFilters(route.query));
const viewer = computed<SearchViewer>(() => ({
  drafts: Boolean(session.user?.is_gm || session.user?.is_admin),
  member: session.user !== null,
  gm: Boolean(session.user?.is_gm),
}));

/** The search's choices: loaded once, they don't depend on the filters. */
const choices = useSearchChoices();

const games = useResource(
  async () => {
    await ready; // `mine` and the drafts need the token
    return apiGet("/games/", {}, apiQuery(filters.value, session.user !== null));
  },
  {
    immediate: false,
    key: () => `games ${JSON.stringify(filters.value)}`,
  },
);

const heading = ref<HTMLElement | null>(null);
const pager = ref<HTMLElement | null>(null);
watch(
  () => route.fullPath,
  () => void games.load(),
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

function search(next: GameFilters): void {
  void router.push({ query: filtersToQuery(next) });
}

function pageLink(page: number) {
  return { query: filtersToQuery({ ...filters.value, page }) };
}
const pagination = computed(() => {
  const data = games.data.value;
  if (!data || data.pages <= 1) return null;
  return { previous: data.page > 1, next: data.page < data.pages, page: data.page };
});

// Live refresh (other members register, GMs post).
const {
  enabled,
  state: refreshState,
  live,
} = useLiveUpdates(games.refresh, {
  topic: () => ({ list: "games" }),
  everyMs: REFRESH_MS,
  ready: () => games.state.value === "ready",
});
</script>

<template>
  <div>
    <PageTour :steps="GAMES_TOUR" :ready="games.state.value === 'ready'" />
    <h1 ref="heading" tabindex="-1" class="text-center font-black text-2xl my-4">
      <i class="ph ph-megaphone" aria-hidden="true"></i> Annonces
    </h1>

    <GameSearchBar
      :filters="filters"
      :systems="choices.data.value?.systems ?? []"
      :vtts="choices.data.value?.vtts ?? []"
      :events="choices.data.value?.events ?? []"
      :viewer="viewer"
      :top-system="choices.data.value?.topSystem"
      :top-vtt="choices.data.value?.topVtt"
      :gms="choices.data.value?.gms"
      @search="search"
    />
    <p v-if="viewer.member && filters.fit.length" class="text-sm text-base-content/70 mt-1">
      <i class="ph ph-heart" aria-hidden="true"></i>
      Selon vos préférences, à régler sur
      <RouterLink to="/profil/?onglet=envies" class="link">votre profil</RouterLink>.
    </p>

    <AutoRefreshSwitch
      v-model="enabled"
      class="mt-1"
      :state="refreshState"
      :every-ms="REFRESH_MS"
      :live="live"
    />
    <LoadStatus
      v-if="isLoadError(games.state.value)"
      state="failed"
      failed="Impossible de charger les annonces."
      :retry="games.load"
    />
    <EmptyState
      v-else-if="games.data.value && games.data.value.items.length === 0"
      role="status"
      class="mt-4"
      icon="ph-magnifying-glass"
      text="Aucune annonce ne correspond à cette recherche."
      hint="Retirez un filtre pour en voir plus."
    />
    <!-- As many shapes as a page holds by default (the "Cartes par page" setting). -->
    <GameCardGrid
      v-else
      :games="games.state.value === 'ready' ? games.data.value!.items : null"
      :skeletons="games.data.value?.per_page ?? 12"
    />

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

    <StaleToast :stale="refreshState === 'failing' || games.stale.value" />
  </div>
</template>
