<script setup lang="ts">
/**
 * An article's sanctions table, folded under it on the rules' page: each breach, then its
 * sanctions the first time, the second… (a column per time, as many as its longest row).
 */
import { computed } from "vue";

import { timeName } from "@shared/sanctions";

import { sanctionClass, type PublishedBreach } from "../rules";

const props = defineProps<{
  breaches: PublishedBreach[];
  /** The article's label (« Article 3 »), for the table's caption. */
  label: string;
}>();

const times = computed(() => Math.max(...props.breaches.map((breach) => breach.steps.length)));
</script>

<template>
  <details class="rounded-box border border-base-content/15 px-4 py-2">
    <summary class="cursor-pointer font-semibold">
      <i class="ph ph-gavel" aria-hidden="true"></i> Sanctions
      <span class="font-normal text-base-content/70">({{ breaches.length }} manquement{{ breaches.length > 1 ? "s" : "" }})</span>
    </summary>
    <!-- Focusable: a keyboard scrolls the table when it is wider than a phone. -->
    <div class="overflow-x-auto mt-2" tabindex="0" role="region" :aria-label="`Sanctions de l'${label}`">
      <table class="table table-sm">
        <caption class="sr-only">Sanctions de l'{{ label }}</caption>
        <thead>
          <tr>
            <th scope="col">Manquement</th>
            <th v-for="time in times" :key="time" scope="col">{{ timeName(time) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="breach in breaches" :key="breach.id">
            <th scope="row" class="font-normal">{{ breach.label }}</th>
            <td v-for="time in times" :key="time" class="font-semibold" :class="breach.steps[time - 1] ? sanctionClass(breach.steps[time - 1]!.level) : ''">
              {{ breach.steps[time - 1]?.name ?? "" }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </details>
</template>
