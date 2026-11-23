<script setup lang="ts">
/** Stop or start a page's background refresh, and what it is doing. */
import { computed } from "vue";

import type { AutoRefreshState } from "@shared/composables/useAutoRefresh";

const props = defineProps<{ state: AutoRefreshState; everyMs: number }>();
const enabled = defineModel<boolean>({ required: true });

const TEXTS = {
  off: "Arrêtée",
  held: "En attente : vous êtes sur la liste",
  failing: "Connexion perdue — données figées",
};
const text = computed(() =>
  props.state === "on" ? `Toutes les ${props.everyMs / 1000} secondes` : TEXTS[props.state],
);
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-1 mb-4 text-sm">
    <label class="flex items-center gap-2 cursor-pointer">
      <input v-model="enabled" type="checkbox" class="toggle toggle-sm toggle-primary" />
      Actualisation automatique
    </label>
    <span :class="state === 'failing' ? 'text-warning-accent' : 'text-base-content/70'">{{ text }}</span>
    <!-- Only the loss is announced: the rest would interrupt for nothing. -->
    <span role="status" class="sr-only">{{ state === "failing" ? TEXTS.failing : "" }}</span>
  </div>
</template>
