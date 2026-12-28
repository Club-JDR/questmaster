<script setup lang="ts">
/**
 * A system page's « Activité au club »: how much the club played it over 3 months,
 * 12 months and since the start (counted like `/stats/`), and when it last did.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import { formatAgo, formatDate } from "@shared/format";

type Activity = Schemas["SystemActivity"];
type Window = Activity["windows"][number];

const props = defineProps<{ activity: Activity }>();

const COLUMNS: Record<Window["period"], string> = {
  quarter: "3 derniers mois",
  year: "12 derniers mois",
  all: "Depuis le début",
};
const ROWS: { key: "oneshots" | "campaigns" | "sessions" | "players"; label: string }[] = [
  { key: "oneshots", label: "One-shots" },
  { key: "campaigns", label: "Campagnes" },
  { key: "sessions", label: "Séances jouées" },
  { key: "players", label: "Joueur·euses différent·es" },
];

const last = computed(() => {
  const iso = props.activity.last_session;
  return iso ? { iso, ago: formatAgo(iso), day: formatDate(iso) } : null;
});
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="activity-heading">
    <div class="card-body p-4 sm:p-6">
      <h2 id="activity-heading" class="card-title text-xl font-black">
        <i class="ph ph-chart-bar" aria-hidden="true"></i> Activité au club
      </h2>
      <template v-if="last">
        <div class="overflow-x-auto">
          <table class="table table-sm" aria-labelledby="activity-heading">
            <thead>
              <tr>
                <th scope="col"><span class="sr-only">Chiffre</span></th>
                <th v-for="window in activity.windows" :key="window.period" scope="col" class="text-right">
                  {{ COLUMNS[window.period] }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in ROWS" :key="row.key">
                <th scope="row" class="font-normal">{{ row.label }}</th>
                <td v-for="window in activity.windows" :key="window.period" class="text-right tabular-nums">
                  {{ window[row.key] }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="text-sm text-base-content/70 mt-2">
          Dernière séance : <time :datetime="last.iso">{{ last.ago }}</time>, le
          {{ last.day }}.
        </p>
      </template>
      <EmptyState v-else section text="Aucune séance de ce système jouée au club pour l'instant." />
    </div>
  </section>
</template>
