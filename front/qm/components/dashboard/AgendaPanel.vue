<script setup lang="ts">
/**
 * "Mon agenda": the latest past sessions, then the
 * next ones, each linking to its game. The dates come formatted (French,
 * Europe/Paris) from the API.
 */
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";

import { useGamePrefetch } from "../../gamePage";

type Row = Schemas["AgendaRow"];

defineProps<{ agenda: Schemas["DashboardResponse"]["agenda"] }>();

const ROLES: Record<Row["role"], { icon: string; classes: string }> = {
  MJ: { icon: "ph-crown", classes: "color-campaign" },
  "Joueur·euse": { icon: "ph-user", classes: "badge-success" },
  Spectateur: { icon: "ph-eye", classes: "badge-outline" },
};

function dateClasses(row: Row, past: boolean): string {
  if (past) return "bg-base-200 text-base-content/70";
  return row.type === "campaign"
    ? "bg-campaign-soft text-campaign-accent"
    : "bg-oneshot-soft text-oneshot-accent";
}

const prefetchOn = useGamePrefetch();
</script>

<template>
  <section aria-labelledby="agenda-heading" class="flex flex-col">
    <h2
      id="agenda-heading"
      class="font-black text-lg mb-0.5 flex items-center justify-center gap-2 text-center"
    >
      <i class="ph ph-calendar-dots" aria-hidden="true"></i> Mon agenda
    </h2>
    <p class="text-center text-xs text-base-content/70 mb-2">Les sessions à venir</p>

    <div class="rounded-box border border-base-300 bg-base-100 flex-1">
      <template
        v-for="group in [
          { key: 'past', label: 'Passées', icon: 'ph-clock-counter-clockwise', rows: agenda.past },
          { key: 'upcoming', label: 'À venir', icon: 'ph-arrow-fat-line-down', rows: agenda.upcoming },
        ]"
        :key="group.key"
      >
        <template v-if="group.rows.length">
          <h3
            class="flex items-center gap-2 px-3 py-1.5 text-xs uppercase font-semibold bg-base-200/50 border-b border-base-300"
            :class="group.key === 'past' ? 'text-base-content/70' : 'text-primary'"
          >
            <i class="ph" :class="group.icon" aria-hidden="true"></i> {{ group.label }}
          </h3>
          <ul class="divide-y divide-base-300 border-b border-base-300 last:border-b-0">
            <li v-for="(row, index) in group.rows" :key="`${row.slug}-${index}`">
              <RouterLink
                :to="`/annonces/${row.slug}/`"
                v-on="prefetchOn(row.slug)"
                class="flex items-center gap-2 px-2 py-1.5 transition-colors hover:bg-base-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              >
                <span
                  class="flex flex-col items-center justify-center w-11 shrink-0 rounded-box py-1 leading-none"
                  :class="dateClasses(row, group.key === 'past')"
                >
                  <span class="text-[0.55rem] uppercase font-semibold">{{ row.dow }}</span>
                  <span class="text-base font-black">{{ row.day }}</span>
                  <span class="text-[0.55rem]">{{ row.month }}</span>
                </span>
                <span class="min-w-0 flex-1">
                  <span class="font-bold text-sm flex items-center gap-1">
                    <i
                      class="ph shrink-0"
                      :class="
                        row.type === 'campaign'
                          ? 'ph-books text-campaign-accent'
                          : 'ph-scroll text-oneshot-accent'
                      "
                      aria-hidden="true"
                    ></i>
                    <span class="truncate">{{ row.name }}</span>
                  </span>
                  <span class="block text-xs text-base-content/70 truncate">
                    <i class="ph ph-clock align-middle" aria-hidden="true"></i>
                    {{ row.time }} · {{ row.meta }}
                  </span>
                </span>
                <span
                  class="badge badge-xs shrink-0"
                  :class="group.key === 'past' ? 'badge-ghost' : ROLES[row.role].classes"
                >
                  <i class="ph" :class="ROLES[row.role].icon" aria-hidden="true"></i>
                  {{ row.role }}
                </span>
              </RouterLink>
            </li>
          </ul>
        </template>
      </template>

      <div v-if="agenda.upcoming.length === 0" class="p-6 text-center text-base-content/70">
        <i class="ph ph-confetti text-2xl stat-icon" aria-hidden="true"></i>
        <p class="mt-1">
          Pas de session à venir.<br />Parcourez les annonces ouvertes ci-dessous&nbsp;!
        </p>
      </div>
    </div>
  </section>
</template>
