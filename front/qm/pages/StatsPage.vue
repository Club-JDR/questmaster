<script setup lang="ts">
/**
 * The club statistics (`/stats/`, public) for a period (`?period=month|year|all`):
 * catalogue tiles, repartition donuts, activity, age ratings, top 10s, then
 * the sessions breakdown (per-game lists for a month only).
 */
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import {
  C_BLUE,
  C_GREEN,
  RESTRICTION_COLORS,
  RYTHME_CAPTIONS,
  conicGradient,
  type Basis,
} from "../components/stats/charts";
import StaleToast from "../components/StaleToast.vue";
import RankedList from "../components/stats/RankedList.vue";
import StatsDonut from "../components/stats/StatsDonut.vue";
import StatsRythme from "../components/stats/StatsRythme.vue";
import { PERIODS, parsePeriod } from "../periods";

const TOP_TYPES = [
  { key: "all", label: "Toutes les annonces" },
  { key: "oneshot", label: "One shots" },
  { key: "campaign", label: "Campagnes" },
] as const;
const MEDALS = ["🥇", "🥈", "🥉"];

const route = useRoute();
const period = computed(() => parsePeriod(route.query));

const stats = useResource(() => apiGet("/stats/", {}, { period: period.value }), {
  immediate: false,
  key: () => `stats ${period.value}`,
});
watch(period, () => void stats.load(), { immediate: true });

const basis = ref<Basis>("parties");
const topType = ref<(typeof TOP_TYPES)[number]["key"]>("all");

const overview = computed(() => stats.data.value?.overview ?? null);
/** What the members say of themselves, the blocks without an answer left out. */
const answers = computed(() => {
  const o = overview.value;
  if (!o) return [];
  const ages = o.ages.map(({ bracket, label, n }) => ({
    label: bracket === "18+" ? `${label} (sans précision)` : label,
    n,
  }));
  return [
    { id: "ages", title: "Tranches d'âge", icon: "ph-cake", rows: ages },
    { id: "genders", title: "Genre", icon: "ph-user", rows: o.genders },
    { id: "experiences", title: "Expérience en JDR", icon: "ph-star", rows: o.experiences },
  ].filter((block) => block.rows.length);
});
const caption = computed(() => {
  const data = stats.data.value;
  return data ? `${RYTHME_CAPTIONS[data.period.bucket]}, ${data.period.description}` : "";
});

const tiles = computed(() => {
  const o = overview.value;
  if (!o) return [];
  return [
    { icon: "ph-dice-six", value: o.catalogue.games, label: "Annonces" },
    { icon: "ph-calendar-check", value: o.catalogue.sessions, label: "Sessions" },
    { icon: "ph-hourglass", value: `~${o.play.hours} h`, label: "Temps de jeu" },
    { icon: "ph-users", value: o.catalogue.users, label: "Membres" },
    { icon: "ph-cube", value: o.catalogue.systems, label: "Systèmes" },
    { icon: "ph-desktop", value: o.catalogue.vtts, label: "VTTs" },
    { icon: "ph-trophy", value: o.catalogue.trophies, label: "Badges" },
  ];
});

const restrictionPie = computed(() => {
  const rows = overview.value?.restriction.rows ?? [];
  return conicGradient(rows.map((r) => ({ color: RESTRICTION_COLORS[r.value]!, value: r.n })));
});
const restrictionLabel = computed(
  () =>
    "Répartition par avertissement : " +
    (overview.value?.restriction.rows ?? []).map((r) => `${r.label} ${r.pct}%`).join(", "),
);

type GamesBySystem = NonNullable<Schemas["StatsGamesBySystem"]>;

/** Systems by name, each with its games by sessions run (most first). */
function gameGroups(bySystem: GamesBySystem) {
  return Object.keys(bySystem)
    .sort((a, b) => a.localeCompare(b, "fr"))
    .map((system) => ({
      system,
      games: Object.entries(bySystem[system]!)
        .map(([slug, info]) => ({ slug, ...info }))
        .sort((a, b) => b.count - a.count),
    }));
}

const gameLists = computed(() => {
  const data = stats.data.value;
  if (!data?.oneshot_games || !data.campaign_games) return null;
  return [
    {
      title: "Liste des OS",
      accent: "text-oneshot-accent",
      icon: "ph-scroll",
      unit: "scénario",
      groups: gameGroups(data.oneshot_games),
    },
    {
      title: "Liste des campagnes",
      accent: "text-campaign-accent",
      icon: "ph-books",
      unit: "campagne",
      groups: gameGroups(data.campaign_games),
    },
  ];
});
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-chart-line" aria-hidden="true"></i> Statistiques
  </h1>

  <nav class="flex justify-center mb-2" aria-label="Période des statistiques">
    <div class="join">
      <RouterLink
        v-for="p in PERIODS"
        :key="p.key"
        :to="{ query: { period: p.key } }"
        class="join-item btn btn-sm"
        :class="{ 'btn-primary': p.key === period }"
        :aria-current="p.key === period ? 'page' : undefined"
        >{{ p.label }}</RouterLink
      >
    </div>
  </nav>

  <p class="text-center text-sm mb-3">
    <RouterLink to="/stats/reseau/" class="link"
      ><i class="ph ph-graph" aria-hidden="true"></i> Le réseau du club : qui a joué avec qui</RouterLink
    >
  </p>

  <LoadStatus
    :state="stats.state.value" :retry="stats.load"
    :skeleton="stats.data.value ? undefined : 'stats'"
    loading="Chargement des statistiques…"
    failed="Impossible de charger les statistiques."
  />

  <div v-if="stats.data.value && overview">
    <p class="text-center text-sm text-base-content/70 mb-4">
      Sur l'ensemble des annonces, {{ stats.data.value.period.description }}
    </p>

    <ul class="flex flex-wrap justify-center gap-3 mb-2">
      <li v-for="tile in tiles" :key="tile.label" class="card bg-base-100 text-center w-32">
        <div class="card-body p-3">
          <i class="ph text-2xl stat-icon self-center mb-1" :class="tile.icon" aria-hidden="true"></i>
          <p class="text-3xl font-black text-primary">{{ tile.value }}</p>
          <p class="text-xs text-base-content/70">{{ tile.label }}</p>
        </div>
      </li>
    </ul>
    <p v-if="stats.data.value.period.start" class="text-center text-xs text-base-content/70 mb-6">
      Membres, systèmes, VTTs et badges : totaux, toutes périodes confondues.
    </p>
    <div v-else class="mb-6"></div>

    <div class="flex justify-center mb-4">
      <div class="join" role="group" aria-label="Base de calcul des ratios">
        <button
          v-for="option in [
            { key: 'parties', label: 'Par annonce' },
            { key: 'sessions', label: 'Par session' },
          ] as const"
          :key="option.key"
          type="button"
          class="join-item btn btn-sm"
          :class="{ 'btn-primary btn-active': basis === option.key }"
          :aria-pressed="basis === option.key"
          @click="basis = option.key"
        >
          {{ option.label }}
        </button>
      </div>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
      <section class="card bg-base-100">
        <div class="card-body">
          <h2 class="card-title justify-center text-base">
            <i class="ph ph-chart-pie-slice" aria-hidden="true"></i> Répartition
          </h2>
          <div class="grid grid-cols-2 gap-4 mt-2">
            <StatsDonut
              title="Type d'annonce"
              a-label="OS"
              b-label="Campagne"
              :percent="overview.type[basis]"
              :a-color="C_GREEN"
              :b-color="C_BLUE"
            />
            <StatsDonut
              title="Rôle"
              a-label="MJ"
              b-label="Joueur·euse"
              :percent="overview.role[basis]"
              :a-color="C_BLUE"
              :b-color="C_GREEN"
            />
          </div>
        </div>
      </section>

      <section class="card bg-base-100">
        <div class="card-body">
          <h2 class="card-title justify-center text-base">
            <i class="ph ph-wave-sine" aria-hidden="true"></i> Activité ({{
              RYTHME_CAPTIONS[stats.data.value.period.bucket]
            }})
          </h2>
          <StatsRythme
            class="mt-2"
            :labels="overview.rythme.labels"
            :values="overview.rythme[basis]"
            :split="overview.rythme.by_type[basis]"
            :caption="caption"
            :unit="basis === 'sessions' ? 'sessions' : 'annonces'"
          />
        </div>
      </section>

      <section class="card bg-base-100">
        <div class="card-body items-center">
          <h2 class="card-title justify-center text-base">
            <i class="ph ph-shield-check" aria-hidden="true"></i> Avertissements
          </h2>
          <div
            class="size-28 rounded-full mt-1 bg-base-200"
            role="img"
            :aria-label="restrictionLabel"
            :style="restrictionPie ? { background: restrictionPie } : undefined"
          ></div>
          <ul class="space-y-1 mt-2 w-full text-xs">
            <li
              v-for="row in overview.restriction.rows"
              :key="row.value"
              class="flex items-center gap-2"
            >
              <span
                class="inline-block size-2.5 rounded-full shrink-0"
                :style="{ background: RESTRICTION_COLORS[row.value] }"
              ></span>
              <span class="flex-1">{{ row.label }}</span>
              <span class="font-mono text-base-content/70">{{ row.n }} · {{ row.pct }}%</span>
            </li>
          </ul>
        </div>
      </section>
    </div>

    <section class="card bg-base-100 mb-6">
      <div class="card-body">
        <div class="flex flex-col items-center gap-1 mb-3">
          <h2 class="card-title text-base">
            <i class="ph ph-ranking" aria-hidden="true"></i> Top 10
          </h2>
          <select
            v-model="topType"
            class="select select-sm select-bordered"
            aria-label="Filtrer le classement par type de partie"
          >
            <option v-for="type in TOP_TYPES" :key="type.key" :value="type.key">
              {{ type.label }}
            </option>
          </select>
          <span class="text-xs text-base-content/70">par nombre d'annonces</span>
        </div>
        <div class="grid grid-cols-2 gap-x-8 gap-y-2">
          <RankedList title="Systèmes" :rows="overview.top_systems[topType]" />
          <RankedList title="VTTs" :rows="overview.top_vtts[topType]" />
        </div>
      </div>
    </section>

    <div v-if="answers.length" class="mb-6">
      <div class="flex flex-wrap gap-4">
        <section
          v-for="block in answers"
          :key="block.id"
          class="card bg-base-100 flex-1 basis-72"
          :aria-labelledby="`${block.id}-title`"
        >
          <div class="card-body items-center">
            <h2 :id="`${block.id}-title`" class="card-title text-base">
              <i class="ph" :class="block.icon" aria-hidden="true"></i> {{ block.title }}
            </h2>
            <ul class="flex flex-wrap justify-center gap-x-6 gap-y-2">
              <li v-for="row in block.rows" :key="row.label" class="text-center">
                <p class="text-2xl font-black text-primary">{{ row.n }}</p>
                <p class="text-xs text-base-content/70">{{ row.label }}</p>
              </li>
            </ul>
          </div>
        </section>
      </div>
      <p class="text-xs text-base-content/70 text-center mt-2">
        Membres actuels qui l'ont indiqué ; une réponse donnée par moins de 5 membres n'est pas affichée.
      </p>
    </div>

    <h2 class="font-bold text-lg mb-4 text-center">
      Sessions {{ stats.data.value.period.description }}
    </h2>

    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
      <div class="card bg-base-100 text-center">
        <div class="card-body">
          <h3 class="card-title justify-center text-oneshot-accent">
            <i class="ph ph-scroll" aria-hidden="true"></i> Sessions OS
          </h3>
          <p class="text-5xl font-black text-oneshot-accent">
            {{ stats.data.value.counts.oneshot }}
          </p>
        </div>
      </div>
      <div class="card bg-base-100 text-center">
        <div class="card-body">
          <h3 class="card-title justify-center text-campaign-accent">
            <i class="ph ph-books" aria-hidden="true"></i> Sessions de Campagnes
          </h3>
          <p class="text-5xl font-black text-campaign-accent">
            {{ stats.data.value.counts.campaign }}
          </p>
        </div>
      </div>
      <div class="card bg-base-100 text-center">
        <div class="card-body">
          <h3 class="card-title justify-center text-primary">
            <i class="ph ph-chart-bar" aria-hidden="true"></i> Total
          </h3>
          <p class="text-5xl font-black text-primary">{{ stats.data.value.counts.total }}</p>
        </div>
      </div>
    </div>

    <div v-if="gameLists" class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
      <section v-for="list in gameLists" :key="list.title" class="card bg-base-100">
        <div class="card-body">
          <h3 class="card-title" :class="list.accent">
            <i class="ph" :class="list.icon" aria-hidden="true"></i> {{ list.title }}
          </h3>
          <div v-for="group in list.groups" :key="group.system" class="mt-3">
            <h4 class="font-semibold text-sm mb-1" :class="list.accent">
              {{ group.system }}
              <span class="text-base-content/70 font-normal"
                >({{ group.games.length }} {{ list.unit }}{{ group.games.length > 1 ? "s" : "" }})</span
              >
            </h4>
            <div class="overflow-x-auto">
              <table class="table table-sm table-zebra w-full">
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col">Nom de la session</th>
                    <th scope="col">MJ</th>
                    <th scope="col">Sessions</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(game, index) in group.games" :key="game.slug">
                    <td>{{ index + 1 }}</td>
                    <td>{{ game.name }}</td>
                    <td>{{ game.gm }}</td>
                    <td>{{ game.count }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <p v-if="list.groups.length === 0" class="text-sm text-base-content/70 mt-2">
            Aucune session.
          </p>
        </div>
      </section>
    </div>

    <section class="card bg-base-100">
      <div class="card-body">
        <h3 id="gm-leaderboard" class="card-title justify-center">
          <i class="ph ph-trophy" aria-hidden="true"></i> Classement des MJs
        </h3>
        <div class="overflow-x-auto">
          <table class="table table-zebra text-center" aria-labelledby="gm-leaderboard">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">MJ</th>
                <th scope="col">Sessions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in stats.data.value.gm_leaderboard" :key="index">
                <td>{{ MEDALS[index] ?? index + 1 }}</td>
                <td>{{ row.name }}</td>
                <td>{{ row.count }}</td>
              </tr>
              <tr v-if="stats.data.value.gm_leaderboard.length === 0">
                <td colspan="3" class="text-base-content/70">
                  Aucune session {{ stats.data.value.period.description }}.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
  <StaleToast :stale="stats.stale.value" />
</template>
