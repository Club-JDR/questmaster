<script setup lang="ts">
/**
 * The dashboard (`/`, `dashboard.j2`): for members, "Mon agenda" and "Mes
 * statistiques" (`?period=`); for everyone, the open games, refreshed every
 * 10 s like the Jinja page (paused in a hidden tab).
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import PageTour from "@shared/components/PageTour.vue";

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

const openGames = useResource(() => apiGet("/dashboard/open-games/"));

const mine = useResource(() => apiGet("/users/me/dashboard/", {}, { period: period.value }), {
  immediate: false,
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
const stale = ref(false);
let timer: number | undefined;
async function poll(): Promise<void> {
  if (document.hidden || openGames.state.value !== "ready") return;
  stale.value = !(await openGames.refresh());
}
onMounted(() => (timer = window.setInterval(() => void poll(), REFRESH_MS)));
onBeforeUnmount(() => window.clearInterval(timer));

defineExpose({ poll });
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
      Bonjour {{ session.user.name }} 👋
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
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6" aria-hidden="true">
          <div class="skeleton h-96 w-full"></div>
          <div class="skeleton h-96 w-full"></div>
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
      <GameCardGrid :games="openGames.data.value?.items ?? null" />
      <div class="text-center mt-4">
        <RouterLink to="/annonces/" class="btn btn-sm btn-ghost" data-tour="dashboard-all-games">
          {{ allLink }} <i class="ph ph-arrow-right" aria-hidden="true"></i>
        </RouterLink>
      </div>
    </section>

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
