<script setup lang="ts">
/**
 * Activity per bucket (day, month or year): bars stacked green (one shots,
 * bottom) and blue (campaigns, top), like the "Type" donut. The whole chart is
 * one image whose label lists every value (WCAG 1.1.1).
 */
import { computed } from "vue";

import { C_BLUE, C_GREEN } from "./charts";

const props = defineProps<{
  labels: string[];
  values: number[];
  split: { oneshot: number[]; campaign: number[] };
  /** "par mois, sur les 12 derniers mois" */
  caption: string;
  /** "sessions" or "annonces" */
  unit: string;
}>();

const max = computed(() => Math.max(...props.values, 0) || 1);
const detail = (index: number) =>
  `${props.labels[index]} : ${props.values[index]} (${props.split.oneshot[index]} OS, ${props.split.campaign[index]} campagne)`;
const summary = computed(() => props.values.map((_, index) => detail(index)).join(", "));
</script>

<template>
  <div>
    <div role="img" :aria-label="`Activité ${caption}, en ${unit} : ${summary}`">
      <div class="flex items-end gap-1 h-16">
        <div
          v-for="(value, index) in values"
          :key="index"
          class="flex-1 flex flex-col items-center justify-end h-full"
          :title="detail(index)"
        >
          <span class="text-[0.55rem] font-mono text-base-content/70 leading-none mb-0.5">{{
            value
          }}</span>
          <div
            class="w-full flex flex-col rounded-t overflow-hidden"
            :style="{ height: `${Math.round((value / max) * 100)}%` }"
          >
            <div :style="{ flexGrow: split.campaign[index], background: C_BLUE }"></div>
            <div :style="{ flexGrow: split.oneshot[index], background: C_GREEN }"></div>
          </div>
        </div>
      </div>
      <div class="flex gap-1 mt-1">
        <div
          v-for="(label, index) in labels"
          :key="index"
          class="flex-1 text-center text-[0.5rem] leading-none tracking-tighter text-base-content/70"
        >
          {{ label }}
        </div>
      </div>
    </div>
    <div class="flex flex-wrap justify-center gap-x-2 mt-1 text-[0.7rem]" aria-hidden="true">
      <span
        ><span class="inline-block size-2 rounded-full align-middle" :style="{ background: C_GREEN }"></span>
        OS</span
      >
      <span
        ><span class="inline-block size-2 rounded-full align-middle" :style="{ background: C_BLUE }"></span>
        Campagne</span
      >
    </div>
  </div>
</template>
