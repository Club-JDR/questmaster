<script setup lang="ts">
/** A two-slice donut (e.g. one shots vs campaigns), with its legend. */
import { computed } from "vue";

import { conicGradient } from "./charts";

const props = defineProps<{
  title: string;
  aLabel: string;
  bLabel: string;
  /** Share of the first slice, in %. */
  percent: number;
  aColor: string;
  bColor: string;
}>();

const rest = computed(() => 100 - props.percent);
const ring = computed(() =>
  conicGradient([
    { color: props.aColor, value: props.percent },
    { color: props.bColor, value: rest.value },
  ]),
);
</script>

<template>
  <figure class="flex flex-col items-center gap-1">
    <div class="relative size-16">
      <div
        class="size-16 rounded-full bg-base-200"
        role="img"
        :aria-label="`${aLabel} ${percent}%, ${bLabel} ${rest}%`"
        :style="ring ? { background: ring } : undefined"
      ></div>
      <div class="absolute inset-0 m-auto size-8 rounded-full bg-base-100"></div>
    </div>
    <figcaption class="text-xs font-semibold text-center">{{ title }}</figcaption>
    <div class="flex flex-wrap justify-center gap-x-2 gap-y-0.5 text-[0.7rem]" aria-hidden="true">
      <span
        ><span class="inline-block size-2 rounded-full align-middle" :style="{ background: aColor }"></span>
        {{ aLabel }} <span class="font-mono">{{ percent }}%</span></span
      >
      <span
        ><span class="inline-block size-2 rounded-full align-middle" :style="{ background: bColor }"></span>
        {{ bLabel }} <span class="font-mono">{{ rest }}%</span></span
      >
    </div>
  </figure>
</template>
