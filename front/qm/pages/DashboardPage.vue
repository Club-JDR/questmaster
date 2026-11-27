<script setup lang="ts">
/**
 * The dashboard (`/`): for members, "Mon agenda" and "Mes
 * statistiques" (`?period=`); for everyone, the open games, refreshed as games
 * change (every 10 s without the live updates) unless stopped; the rest when going
 * back to the tab.
 */
import { computed, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import { useAutoRefresh } from "@shared/composables/useAutoRefresh";
import { useLiveUpdates } from "@shared/composables/useLiveUpdates";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import PageTour from "@shared/components/PageTour.vue";

import AutoRefreshSwitch from "../components/AutoRefreshSwitch.vue";
import StaleToast from "../components/StaleToast.vue";
import AgendaPanel from "../components/dashboard/AgendaPanel.vue";
import MyStatsPanel from "../components/dashboard/MyStatsPanel.vue";
import GameCardGrid from "../components/games/GameCardGrid.vue";
import { DASHBOARD_TOUR } from "../tours";
import { parsePeriod } from "../periods";

const REFRESH_MS = 10_000;

const route = useRoute();
const { session, ready } = useSession();

const period = computed(() => parsePeriod(route.query));
const member = computed(() => session.status === "authenticated");

const openGames = useResource(() => apiGet("/dashboard/open-games/"), {
  key: () => "open-games",
});

const mine = useResource(() => apiGet("/users/me/dashboard/", {}, { period: period.value }), {
  immediate: false,
  key: () => `dashboard ${period.value}`,
});
// The previous figures stay on screen (marked busy) while another period loads.
watch(
  period,
  async () => {
    await ready;
    if (member.value) void mine.load();
  },
  { immediate: true },
);

// A tour started from the "Aide" menu waits for the panels it points at.
const tourReady = computed(
  () => openGames.state.value !== "loading" && (!member.value || mine.state.value !== "loading"),
);

const allLink = computed(() => {
  const hidden = openGames.data.value?.hidden ?? 0;
  return hidden > 0 ? `Voir toutes les annonces (${hidden} de plus)` : "Voir toutes les annonces";
});

// Live refresh of the open games (other members register, GMs post).
const {
  enabled,
  state: refreshState,
  live,
} = useLiveUpdates(openGames.refresh, {
  topic: () => ({ list: "games" }),
  everyMs: REFRESH_MS,
  ready: () => openGames.state.value === "ready",
});
useAutoRefresh(mine.refresh, {
  everyMs: REFRESH_MS,
  periodic: () => false,
  ready: () => member.value && mine.state.value === "ready",
});
</script>

<template>
  <div>
    <PageTour
      hint="first_visit"
      title="Première visite sur QuestMaster ?"
      text="Une visite d'une minute : votre tableau de bord, les annonces et les menus."
      :steps="DASHBOARD_TOUR"
      :ready="tourReady"
    />
    <h1 class="text-center font-black text-2xl mt-4 mb-1">
      <i class="ph ph-gauge" aria-hidden="true"></i> Tableau de bord
    </h1>
    <p v-if="session.user" class="text-center text-base-content/70 mb-6">
      Bonjour {{ session.user.name }} 👋 ·
      <RouterLink to="/profil/" class="link link-primary">Voir mon profil</RouterLink>
    </p>
    <div v-else class="mb-6"></div>

    <template v-if="member">
      <div
        v-if="mine.data.value"
        data-tour="dashboard-personal"
        class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8 items-stretch"
        :aria-busy="mine.state.value === 'loading'"
      >
        <AgendaPanel :agenda="mine.data.value.agenda" />
        <MyStatsPanel :stats="mine.data.value.stats" :period="period" />
      </div>
      <div
        v-else-if="mine.state.value === 'failed' || mine.state.value === 'not-found'"
        role="alert"
        class="alert alert-warning mb-8"
      >
        <i class="ph ph-warning" aria-hidden="true"></i>
        <span>Impossible de charger votre agenda et vos statistiques pour le moment.</span>
      </div>
      <div v-else class="mb-8">
        <!-- AgendaPanel and MyStatsPanel: their headings, then their boxes (the agenda's grows with it). -->
        <div class="skeleton-page grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch" aria-hidden="true">
          <div class="flex flex-col">
            <div class="text-lg mb-0.5 text-center"><span class="skeleton inline-block align-middle h-5 w-36"></span></div>
            <p class="text-xs mb-2 text-center"><span class="skeleton inline-block align-middle h-3 w-28"></span></p>
            <div class="skeleton rounded-box flex-1 min-h-37"></div>
          </div>
          <div class="flex flex-col">
            <div class="text-lg mb-0.5 text-center"><span class="skeleton inline-block align-middle h-5 w-44"></span></div>
            <div class="flex justify-center mb-1"><div class="skeleton h-6 w-44"></div></div>
            <p class="text-xs mb-2 text-center"><span class="skeleton inline-block align-middle h-3 w-64 max-w-full"></span></p>
            <div class="skeleton rounded-box h-186"></div>
          </div>
        </div>
        <p role="status" class="sr-only">Chargement de votre agenda et de vos statistiques…</p>
      </div>
    </template>

    <div
      v-if="openGames.state.value === 'failed' || openGames.state.value === 'not-found'"
      role="alert"
      class="alert alert-error mt-4"
    >
      <i class="ph ph-x-circle" aria-hidden="true"></i>
      <span>Impossible de charger les annonces ouvertes. Réessayez dans un instant.</span>
    </div>
    <div
      v-else-if="openGames.data.value && openGames.data.value.items.length === 0"
      role="note"
      class="alert alert-info mt-4"
    >
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Aucune annonce ouverte pour le moment.</span>
    </div>
    <section v-else aria-labelledby="open-heading" data-tour="dashboard-open-games">
      <h2
        id="open-heading"
        class="font-black text-xl mb-3 flex items-center justify-center gap-2 text-center"
      >
        <i class="ph ph-megaphone" aria-hidden="true"></i> Annonces ouvertes
      </h2>
      <AutoRefreshSwitch v-model="enabled" :state="refreshState" :every-ms="REFRESH_MS" :live="live" />
      <!-- As many shapes as the section shows by default (the "Annonces ouvertes" setting). -->
      <GameCardGrid :games="openGames.data.value?.items ?? null" :skeletons="8" />
      <div class="text-center mt-4">
        <RouterLink to="/annonces/" class="btn btn-sm btn-ghost" data-tour="dashboard-all-games">
          {{ allLink }} <i class="ph ph-arrow-right" aria-hidden="true"></i>
        </RouterLink>
      </div>
    </section>

    <StaleToast
      :stale="refreshState === 'failing' || openGames.stale.value || mine.stale.value"
    />
  </div>
</template>
