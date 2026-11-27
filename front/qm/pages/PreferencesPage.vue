<script setup lang="ts">
/**
 * A member's preferences (`/preferences/`), one section at a time picked in a
 * side menu (`?onglet=`): what they like to play (the game list's « Mes envies »
 * and « Dans mes dispos »), their saved searches, then, for a GM, the values a
 * new game form starts with. A section is drawn on its first visit and kept
 * (its unsaved values with it).
 */
import { computed, reactive, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import GameDefaultsForm from "../components/preferences/GameDefaultsForm.vue";
import PlayerPreferencesForm from "../components/preferences/PlayerPreferencesForm.vue";
import SavedSearchesManager from "../components/preferences/SavedSearchesManager.vue";

type Tab = "envies" | "recherches" | "annonces";

const route = useRoute();
const { session, ready } = useSession();

const isGm = computed(() => Boolean(session.user?.is_gm));
const tabs = computed(() => {
  const all: { id: Tab; label: string; icon: string }[] = [
    { id: "envies", label: "Mes envies de jeu", icon: "ph-heart" },
    { id: "recherches", label: "Mes recherches", icon: "ph-bookmark-simple" },
  ];
  if (isGm.value) all.push({ id: "annonces", label: "Mes annonces (MJ)", icon: "ph-crown" });
  return all;
});
const current = computed<Tab>(() => {
  const asked = route.query.onglet;
  return tabs.value.find((tab) => tab.id === asked)?.id ?? "envies";
});
const visited = reactive(new Set<Tab>());
watch(current, (tab) => visited.add(tab), { immediate: true });

/** A section's address: the page's, `?onglet=` but for the first one. */
function sectionLink(tab: Tab) {
  return { query: { ...route.query, onglet: tab === "envies" ? undefined : tab } };
}

/** Everything the forms read, at once (the saved searches load on their own). */
const page = useResource(async () => {
  await ready;
  const [player, gm, systems, vtts] = await Promise.all([
    apiGet("/users/me/player-preferences/"),
    session.user?.is_gm ? apiGet("/users/me/preferences/") : null,
    apiGet("/systems/"),
    apiGet("/vtts/"),
  ]);
  return { player, gameDefaults: gm?.game_defaults ?? null, systems, vtts };
});
</script>

<template>
  <div class="max-w-5xl mx-auto">
    <h1 class="text-center font-black text-2xl my-4">
      <i class="ph ph-sliders-horizontal" aria-hidden="true"></i> Mes préférences
    </h1>

    <div class="flex flex-col md:flex-row gap-4 items-start">
      <nav class="w-full md:w-56 shrink-0" aria-label="Sections des préférences">
        <div class="card glass-nav bg-base-100 md:sticky md:top-24">
          <ul class="menu w-full max-md:menu-horizontal max-md:flex-nowrap max-md:overflow-x-auto max-md:justify-center">
            <li v-for="tab in tabs" :key="tab.id">
              <RouterLink
                :to="sectionLink(tab.id)"
                replace
                class="whitespace-nowrap"
                :class="{ 'menu-active': current === tab.id }"
                :aria-current="current === tab.id ? 'page' : undefined"
              >
                <i class="ph" :class="tab.icon" aria-hidden="true"></i> {{ tab.label }}
              </RouterLink>
            </li>
          </ul>
        </div>
      </nav>

      <!-- Each section names itself (its own h2). -->
      <div class="flex-1 min-w-0 w-full">

        <div v-show="current === 'envies'">
          <template v-if="visited.has('envies')">
            <LoadStatus
              :state="page.state.value"
              loading="Chargement de vos envies de jeu…"
              failed="Impossible de charger vos préférences."
            >
              <template v-if="!page.data.value" #skeleton>
                <div class="card bg-base-100">
                  <div class="p-4 space-y-5">
                    <div class="skeleton h-4 w-3/4"></div>
                    <div class="space-y-2">
                      <div class="skeleton h-4 w-24"></div>
                      <div class="flex gap-1.5">
                        <div v-for="index in 3" :key="index" class="skeleton h-7 w-28 rounded-full"></div>
                      </div>
                      <div class="skeleton h-8 w-72 max-w-full"></div>
                    </div>
                    <div class="flex flex-wrap gap-4">
                      <div v-for="index in 4" :key="index" class="skeleton h-5 w-24"></div>
                    </div>
                    <div class="space-y-3">
                      <div class="skeleton h-4 w-32"></div>
                      <div v-for="index in 7" :key="index" class="flex items-center gap-4">
                        <div class="skeleton h-5 w-20"></div>
                        <div class="skeleton h-8 w-64 max-w-[60%]"></div>
                      </div>
                    </div>
                    <div class="skeleton h-10 w-full"></div>
                  </div>
                </div>
              </template>
            </LoadStatus>
            <PlayerPreferencesForm
              v-if="page.data.value"
              :saved="page.data.value.player"
              :systems="page.data.value.systems"
              :vtts="page.data.value.vtts"
            />
          </template>
        </div>

        <div v-show="current === 'recherches'">
          <SavedSearchesManager v-if="visited.has('recherches')" />
        </div>

        <div v-if="isGm" v-show="current === 'annonces'">
          <template v-if="visited.has('annonces')">
            <LoadStatus
              :state="page.state.value"
              :skeleton="page.data.value ? undefined : 'form'"
              loading="Chargement des préférences d'annonce…"
              failed="Impossible de charger vos préférences."
            />
            <GameDefaultsForm
              v-if="page.data.value?.gameDefaults"
              :saved="page.data.value.gameDefaults"
              :systems="page.data.value.systems"
              :vtts="page.data.value.vtts"
            />
          </template>
        </div>
      </div>
    </div>
  </div>
</template>
