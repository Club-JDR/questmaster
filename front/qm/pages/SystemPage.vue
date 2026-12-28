<script setup lang="ts">
/**
 * A system's public page (`/systemes/<id>/`): its description, then who ran it
 * and who wants to play or run it (purely informational matchmaking: no
 * contact feature). Members declare their own interest from here. Its open
 * games come first, a few of them, with a link to the full search, then how much
 * the club plays it.
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet, apiPost } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { loginUrl, useSession } from "@shared/composables/useSession";
import { isLoadError, useResource } from "@shared/composables/useResource";

import StaleToast from "../components/StaleToast.vue";
import GameCardGrid from "../components/games/GameCardGrid.vue";
import SystemActivity from "../components/system/SystemActivity.vue";
import { memberPath } from "../members";
import UserAvatar from "@shared/components/UserAvatar.vue";

type Role = "player" | "gm";

const route = useRoute();
const { session } = useSession();
const systemId = computed(() => Number(route.params.id));

const page = useResource(
  async () => {
    const [system, matchmaking] = await Promise.all([
      apiGet("/systems/{id}/", { id: systemId.value }),
      apiGet("/systems/{id}/matchmaking/", { id: systemId.value }),
    ]);
    return { system, matchmaking };
  },
  { immediate: false, key: () => `system ${systemId.value}` },
);
/** How many open games the page shows: one row on wide screens, the rest is in the search. */
const OPEN_GAMES_SHOWN = 4;

// Apart from the page: the system still shows if its games fail to load.
const openGames = useResource(
  () =>
    apiGet("/games/", {}, { status: ["open"], system_id: systemId.value, per_page: OPEN_GAMES_SHOWN }),
  { immediate: false, key: () => `system games ${systemId.value}` },
);
watch(
  systemId,
  () => {
    void page.load();
    void openGames.load();
  },
  { immediate: true },
);
watch(
  page.data,
  (data) => {
    if (data) document.title = pageTitle(data.system.name);
  },
  { immediate: true },
);

const lists = computed(() => {
  const matchmaking = page.data.value?.matchmaking;
  if (!matchmaking) return [];
  return [
    { title: "MJ qui l'ont fait tourner", icon: "ph-crown", users: matchmaking.gm_history },
    { title: "MJ intéressé·es", icon: "ph-crown-simple", users: matchmaking.gms_interested },
    { title: "Joueur·euses intéressé·es", icon: "ph-users", users: matchmaking.players_interested },
  ];
});

const toggles = computed(() => {
  const mine = page.data.value?.matchmaking.my_interests;
  const roles: { role: Role; on: string; off: string }[] = [
    { role: "player", on: "Intéressé·e pour jouer", off: "Je veux jouer à ce système" },
  ];
  if (session.user?.is_gm) {
    roles.push({
      role: "gm",
      on: "Intéressé·e pour le faire tourner",
      off: "Je veux faire tourner ce système",
    });
  }
  return roles.map((toggle) => ({ ...toggle, pressed: mine?.[toggle.role] ?? false }));
});

const { busy, run } = useAction();
const saved = ref("");
const failure = ref("");

async function toggleInterest(role: Role): Promise<void> {
  await run(
    async () => {
      saved.value = "";
      failure.value = "";
      const { added } = await apiPost("/systems/{id}/interests/", { id: systemId.value }, { role });
      // Also supersedes a reload started before the write.
      if (!(await page.refresh())) throw new Error("Interests not reloaded");
      saved.value = added ? "Intérêt enregistré." : "Intérêt retiré.";
    },
    () => {
      failure.value = "Impossible d'enregistrer votre intérêt. Réessayez.";
    },
  );
}

const searchUrl = computed(() => `/annonces/?system=${systemId.value}`);
const searchLabel = computed(() => {
  const total = openGames.data.value?.total ?? 0;
  return total > OPEN_GAMES_SHOWN ? `Voir les ${total} annonces ouvertes` : "Rechercher les annonces de ce système";
});
</script>

<template>
  <div class="max-w-6xl mx-auto space-y-4">
    <!-- While loading, the skeleton draws the name where it will be: the heading stays for screen readers.
         An error has its own. -->
    <h1 v-if="page.state.value === 'loading'" class="sr-only">Système</h1>
    <LoadStatus
      :state="page.state.value"
      :skeleton="page.data.value ? undefined : 'card'"
      loading="Chargement du système…"
      not-found="Système introuvable."
      failed="Impossible de charger ce système."
      page
      :retry="page.load"
    >
      <template v-if="page.state.value === 'not-found'" #actions>
        <RouterLink to="/systemes/" class="btn btn-primary">
          <i class="ph-bold ph-dice-five" aria-hidden="true"></i> Voir les systèmes
        </RouterLink>
        <RouterLink to="/" class="btn btn-ghost">
          <i class="ph-bold ph-house" aria-hidden="true"></i> Revenir à l'accueil
        </RouterLink>
      </template>
    </LoadStatus>

    <template v-if="page.data.value">
      <div class="card bg-base-100">
        <div class="card-body p-4 sm:p-6">
          <div class="flex items-center gap-4">
            <div
              class="w-16 h-16 rounded-full bg-base-200 overflow-hidden flex items-center justify-center shrink-0"
            >
              <img
                v-if="page.data.value.system.icon"
                :src="page.data.value.system.icon"
                alt=""
                class="w-full h-full object-cover"
              />
              <i v-else class="ph ph-dice-five text-2xl text-base-content/70" aria-hidden="true"></i>
            </div>
            <div class="min-w-0">
              <h1 class="text-2xl font-black">{{ page.data.value.system.name }}</h1>
            </div>
          </div>

          <!-- Sanitized server-side (core/web/markdown.py). -->
          <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
          <div
            v-if="page.data.value.system.description_html"
            class="prose prose-sm max-w-none leading-relaxed mt-4"
            v-html="page.data.value.system.description_html"
          ></div>
          <!-- eslint-enable vue/no-v-html -->

          <p v-if="page.data.value.system.reference_url" class="mt-3">
            <a
              :href="page.data.value.system.reference_url"
              target="_blank"
              rel="noopener noreferrer"
              class="link link-primary inline-flex items-center gap-1"
            >
              Fiche de référence pour {{ page.data.value.system.name }}
              <i class="ph ph-arrow-square-out" aria-hidden="true"></i>
              <span class="sr-only">(nouvel onglet)</span>
            </a>
          </p>

          <p
            v-if="!page.data.value.system.description_html && !page.data.value.system.reference_url"
            class="mt-4 text-base-content/70 text-sm"
          >
            Aucune description pour ce système.
          </p>
        </div>
      </div>

      <section class="card bg-base-100" aria-labelledby="open-games-heading">
        <div class="card-body p-4 sm:p-6">
          <h2 id="open-games-heading" class="card-title text-xl font-black">
            <i class="ph ph-megaphone" aria-hidden="true"></i> Annonces ouvertes
          </h2>
          <LoadStatus
            v-if="isLoadError(openGames.state.value)"
            state="failed"
            failed="Impossible de charger les annonces de ce système."
            :retry="openGames.load"
          />
          <p v-else-if="openGames.data.value?.items.length === 0" class="text-base-content/70 py-4">
            Aucune annonce ouverte pour ce système en ce moment.
          </p>
          <GameCardGrid v-else :games="openGames.data.value?.items ?? null" :skeletons="OPEN_GAMES_SHOWN" />
          <p class="text-right mt-2">
            <RouterLink :to="searchUrl" class="link link-primary text-sm">
              {{ searchLabel }} <i class="ph ph-arrow-right" aria-hidden="true"></i>
            </RouterLink>
          </p>
        </div>
      </section>

      <SystemActivity :activity="page.data.value.matchmaking.activity" />

      <section
        v-if="session.status === 'authenticated'"
        class="card bg-base-100"
        aria-labelledby="interest-heading"
      >
        <div class="card-body p-4 sm:p-6">
          <h2
            id="interest-heading"
            class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
          >
            <i class="ph ph-hand-waving" aria-hidden="true"></i> Votre intérêt
          </h2>
          <p class="text-xs text-base-content/70 -mt-1">
            Purement informatif : cela n'inscrit à rien et ne contacte personne. Un·e MJ qui voit de
            la demande vous recontactera directement, en dehors du site.
          </p>
          <div class="flex flex-wrap gap-2 mt-2">
            <button
              v-for="toggle in toggles"
              :key="toggle.role"
              type="button"
              class="btn btn-sm gap-1"
              :class="toggle.pressed ? 'btn-primary' : 'btn-outline'"
              :aria-pressed="toggle.pressed"
              :disabled="busy"
              @click="toggleInterest(toggle.role)"
            >
              <i
                class="ph"
                :class="toggle.pressed ? 'ph-check-circle' : 'ph-plus-circle'"
                aria-hidden="true"
              ></i>
              {{ toggle.pressed ? toggle.on : toggle.off }}
            </button>
          </div>
          <!-- Always rendered: a live region inserted with its text is often not announced. -->
          <p role="status" class="text-sm text-success-accent empty:hidden mt-2">{{ saved }}</p>
          <p v-if="failure" role="alert" class="text-sm text-error-accent mt-2">{{ failure }}</p>
        </div>
      </section>
      <div v-else-if="session.status === 'anonymous'" role="alert" class="alert alert-info text-sm">
        <i class="ph ph-info" aria-hidden="true"></i>
        <span
          ><a :href="loginUrl(route.fullPath)" class="link font-semibold">Connectez-vous</a> pour déclarer votre
          intérêt.</span
        >
      </div>

      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <section
          v-for="(list, index) in lists"
          :key="list.title"
          class="card bg-base-100"
          :aria-labelledby="`matchmaking-${index}`"
        >
          <div class="card-body p-4">
            <h2
              :id="`matchmaking-${index}`"
              class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
            >
              <i class="ph" :class="list.icon" aria-hidden="true"></i> {{ list.title }}
            </h2>
            <ul v-if="list.users.length" class="space-y-2 mt-2">
              <li v-for="user in list.users" :key="user.id" class="flex items-center gap-2 text-sm">
                <UserAvatar :user="user" size="sm" />
                <RouterLink :to="memberPath(user.id)" class="truncate link link-hover">{{ user.name }}</RouterLink>
              </li>
            </ul>
            <EmptyState v-else section text="Personne pour l'instant." />
          </div>
        </section>
      </div>
    </template>
    <StaleToast :stale="page.stale.value || openGames.stale.value" />
  </div>
</template>
