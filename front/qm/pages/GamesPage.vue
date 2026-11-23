<script setup lang="ts">
/**
 * The game lists: every announcement (`/annonces/`, refreshed
 * every 10 s), a special event's (`/annonces/evenement/<id>/`),
 * "Mes annonces" (as GM) and "Mes parties" (as player). Which one comes from
 * the route's `meta.gameList`; the filters live in the query string.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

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
  const [systems, vtts] = await Promise.all([apiGet("/systems/"), apiGet("/vtts/")]);
  return { systems, vtts };
});

const event = useResource(
  async () => (eventId.value ? apiGet("/special-events/{id}/", { id: eventId.value }) : null),
  { immediate: false },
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
  { immediate: false },
);

const heading = ref<HTMLElement | null>(null);
const pager = ref<HTMLElement | null>(null);
const title = computed(() => {
  if (kind.value === "event" && event.data.value) return `Annonces – ${event.data.value.name}`;
  return route.meta.title ?? "Annonces";
});
watch(title, (value) => (document.title = pageTitle(value)));

watch(eventId, () => void event.load(), { immediate: true });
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

// Live refresh of the full list (other members register, GMs post).
const stale = ref(false);
let timer: number | undefined;
async function poll(): Promise<void> {
  if (document.hidden || games.state.value !== "ready") return;
  stale.value = !(await games.refresh());
}
onMounted(() => {
  if (kind.value === "all") timer = window.setInterval(() => void poll(), REFRESH_MS);
});
onBeforeUnmount(() => window.clearInterval(timer));

defineExpose({ poll });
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
        @search="search"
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

    <!-- Always rendered: a live region inserted with its text is often not announced. -->
    <p role="status" class="sr-only">{{ stale ? "Connexion perdue — données figées" : "" }}</p>
    <div v-if="stale" class="toast toast-end toast-bottom z-50" aria-hidden="true">
      <div class="alert alert-warning shadow-lg py-2 px-3 text-sm gap-2">
        <i class="ph ph-wifi-slash"></i>
        <span>Connexion perdue — données figées</span>
      </div>
    </div>
  </div>
</template>
