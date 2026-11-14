<script setup lang="ts">
/** A numbered top list (name, count). */
import type { Schemas } from "@shared/api/client";

defineProps<{ title: string; rows: Schemas["StatsRanked"] }>();
</script>

<template>
  <div>
    <h3 class="text-sm font-bold mb-1 text-center">{{ title }}</h3>
    <ol class="space-y-1 max-w-xs mx-auto">
      <li v-for="(row, index) in rows" :key="row.name" class="flex items-start gap-2 text-xs">
        <span class="w-4 shrink-0 text-center font-black text-base-content/70">{{ index + 1 }}</span>
        <span class="flex-1 leading-tight break-words">{{ row.name }}</span>
        <span class="shrink-0 font-mono text-[0.7rem] text-base-content/70">{{ row.n }}</span>
      </li>
      <li v-if="rows.length === 0" class="text-xs text-base-content/70 text-center italic">—</li>
    </ol>
  </div>
</template>
