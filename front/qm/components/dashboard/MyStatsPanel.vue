<script setup lang="ts">
/**
 * "Mes statistiques" (`dashboard_panels.j2`) for a period: headline figures,
 * the role and type donuts, the rhythm, the top systems and the "Réseau"
 * (GMs and table-mates, listed in a dialog). The period is the route's
 * `?period=`; the ratios' basis (per game or per session) is local.
 */
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { PERIODS, type Period } from "../../periods";
import { C_BLUE, C_GREEN, RYTHME_CAPTIONS, type Basis } from "../stats/charts";
import RankedList from "../stats/RankedList.vue";
import StatsDonut from "../stats/StatsDonut.vue";
import StatsRythme from "../stats/StatsRythme.vue";

const props = defineProps<{ stats: Schemas["DashboardStats"]; period: Period }>();

const BASES: { key: Basis; label: string }[] = [
  { key: "parties", label: "Par annonce" },
  { key: "sessions", label: "Par session" },
];

const basis = ref<Basis>("parties");
const people = ref<"gms" | "players">("gms");
const dialogOpen = ref(false);

/** Badges and the network ignore the period: say so when one is chosen. */
const allTime = computed(() => (props.stats.period.start ? " (depuis le début)" : ""));
const bucket = computed(() => RYTHME_CAPTIONS[props.stats.period.bucket] ?? "");
const caption = computed(() => `${bucket.value}, ${props.stats.period.description}`);

const tiles = computed(() => [
  {
    icon: "ph-hourglass",
    value: `~${props.stats.play_hours_total} h`,
    label: "Temps de jeu",
    detail: `~${props.stats.play_hours_player} h joueur·euse · ~${props.stats.play_hours_gm} h MJ`,
  },
  { icon: "ph-trophy", value: props.stats.badges, label: `Badges${allTime.value}` },
  { icon: "ph-dice-five", value: props.stats.games_count, label: "Annonces" },
  { icon: "ph-calendar-check", value: props.stats.sessions_count, label: "Sessions" },
]);

const dialog = computed(() =>
  people.value === "gms"
    ? {
        title: "MJ avec qui j'ai joué",
        icon: "ph-crown",
        iconClass: "text-campaign-accent",
        rows: props.stats.network.gms,
      }
    : {
        title: "Joueur·euses croisé·es",
        icon: "ph-users-three",
        iconClass: "text-oneshot-accent",
        rows: props.stats.network.players,
      },
);

function showPeople(which: "gms" | "players"): void {
  people.value = which;
  dialogOpen.value = true;
}
</script>

<template>
  <section aria-labelledby="stats-heading" class="flex flex-col">
    <h2
      id="stats-heading"
      class="font-black text-lg mb-0.5 flex items-center justify-center gap-2 text-center"
    >
      <i class="ph ph-chart-pie-slice" aria-hidden="true"></i> Mes statistiques
    </h2>
    <nav class="flex justify-center mb-1" aria-label="Période des statistiques">
      <div class="join">
        <RouterLink
          v-for="p in PERIODS"
          :key="p.key"
          :to="{ query: { period: p.key } }"
          class="join-item btn btn-xs"
          :class="{ 'btn-primary': p.key === period }"
          :aria-current="p.key === period ? 'page' : undefined"
          >{{ p.label }}</RouterLink
        >
      </div>
    </nav>
    <p class="text-center text-xs text-base-content/70 mb-2">
      Sur l'ensemble de votre activité, {{ stats.period.description }}
    </p>

    <div class="rounded-box border border-base-300 bg-base-100 p-3 space-y-2 flex-1">
      <div>
        <h3 class="text-sm font-bold mb-1 text-center">Vue d'ensemble</h3>
        <ul class="grid grid-cols-2 gap-1.5 text-center">
          <li v-for="tile in tiles" :key="tile.icon" class="rounded-box p-1.5">
            <i class="ph text-lg stat-icon mb-1" :class="tile.icon" aria-hidden="true"></i>
            <p class="text-xl font-black text-primary leading-tight">{{ tile.value }}</p>
            <p class="text-xs text-base-content/70">{{ tile.label }}</p>
            <p v-if="tile.detail" class="text-[0.65rem] text-base-content/70">{{ tile.detail }}</p>
          </li>
        </ul>
      </div>

      <div class="flex justify-center">
        <div class="join" role="group" aria-label="Base de calcul des ratios">
          <button
            v-for="option in BASES"
            :key="option.key"
            type="button"
            class="join-item btn btn-xs"
            :class="{ 'btn-primary btn-active': basis === option.key }"
            :aria-pressed="basis === option.key"
            @click="basis = option.key"
          >
            {{ option.label }}
          </button>
        </div>
      </div>

      <div class="grid grid-cols-2 gap-2">
        <StatsDonut
          title="Rôle"
          a-label="MJ"
          b-label="Joueur"
          :percent="stats.role[basis]"
          :a-color="C_BLUE"
          :b-color="C_GREEN"
        />
        <StatsDonut
          title="Type"
          a-label="OS"
          b-label="Campagne"
          :percent="stats.type[basis]"
          :a-color="C_GREEN"
          :b-color="C_BLUE"
        />
      </div>

      <div class="divider my-0"></div>

      <div>
        <h3 class="text-sm font-bold mb-1 text-center">Rythme ({{ bucket }})</h3>
        <StatsRythme
          :labels="stats.rythme.labels"
          :values="stats.rythme[basis]"
          :split="stats.rythme.by_type[basis]"
          :caption="caption"
          :unit="basis === 'sessions' ? 'sessions' : 'annonces'"
        />
      </div>

      <div class="divider my-0"></div>

      <div class="grid grid-cols-2 gap-x-8 gap-y-2">
        <RankedList title="Top systèmes (joueur)" :rows="stats.top_systems.player[basis]" />
        <RankedList title="Top systèmes (MJ)" :rows="stats.top_systems.gm[basis]" />
      </div>

      <div class="divider my-0"></div>

      <div>
        <h3 class="text-sm font-bold mb-1 text-center">Réseau{{ allTime }}</h3>
        <div class="grid grid-cols-2 gap-2 text-center">
          <button
            type="button"
            class="flex flex-col items-center rounded-box p-1.5 hover:bg-base-200 transition-colors disabled:cursor-default disabled:hover:bg-transparent"
            aria-haspopup="dialog"
            :disabled="!stats.network.gm_count"
            @click="showPeople('gms')"
          >
            <i class="ph ph-crown text-lg stat-icon stat-icon-campaign mb-1" aria-hidden="true"></i>
            <span class="text-xl font-black text-campaign-accent leading-tight">{{
              stats.network.gm_count
            }}</span>
            <span class="text-xs text-base-content/70">MJ différents</span>
          </button>
          <button
            type="button"
            class="flex flex-col items-center rounded-box p-1.5 hover:bg-base-200 transition-colors disabled:cursor-default disabled:hover:bg-transparent"
            aria-haspopup="dialog"
            :disabled="!stats.network.player_count"
            @click="showPeople('players')"
          >
            <i
              class="ph ph-users-three text-lg stat-icon stat-icon-oneshot mb-1"
              aria-hidden="true"
            ></i>
            <span class="text-xl font-black text-oneshot-accent leading-tight">{{
              stats.network.player_count
            }}</span>
            <span class="text-xs text-base-content/70">joueur·euses croisé·es</span>
          </button>
        </div>
      </div>
    </div>

    <ModalDialog
      v-model:open="dialogOpen"
      :title="dialog.title"
      :icon="dialog.icon"
      :icon-class="dialog.iconClass"
    >
      <ul class="py-3 space-y-2 max-h-80 overflow-y-auto">
        <li v-for="(person, index) in dialog.rows" :key="index" class="flex items-center gap-3">
          <span class="avatar">
            <span class="w-8 rounded-full"><img :src="person.avatar" alt="" /></span>
          </span>
          <span class="flex-1 truncate">{{ person.name }}</span>
          <span class="badge badge-sm badge-ghost"
            >{{ person.n }} annonce{{ person.n > 1 ? "s" : "" }}</span
          >
        </li>
      </ul>
      <div class="modal-action">
        <button type="button" class="btn" @click="dialogOpen = false">Fermer</button>
      </div>
    </ModalDialog>
  </section>
</template>
