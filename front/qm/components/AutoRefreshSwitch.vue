<script setup lang="ts">
/**
 * Stop or start a page's background refresh, and what it is doing (`StaleToast.vue`
 * announces its failures); `live`: the page follows the changes as they happen.
 */
import { computed } from "vue";

import type { AutoRefreshState } from "@shared/composables/useAutoRefresh";

/** No `everyMs`: without the live updates, only when going back to the tab. */
const props = defineProps<{ state: AutoRefreshState; everyMs?: number; live?: boolean }>();
const enabled = defineModel<boolean>({ required: true });

const TEXTS = {
  off: "arrêtée",
  held: "en attente, le temps de votre saisie",
  failing: "connexion perdue",
};
const text = computed(() => {
  if (props.state !== "on") return TEXTS[props.state];
  if (props.live) return "en direct";
  return props.everyMs ? `toutes les ${props.everyMs / 1000} secondes` : "au retour sur l'onglet";
});
</script>

<template>
  <!-- Discreet: an icon at the right edge, in the gap above the list. -->
  <div class="flex justify-end h-6 -mb-3">
    <div class="tooltip tooltip-left relative z-10" :data-tip="`Actualisation automatique : ${text}`">
      <button
        type="button"
        role="switch"
        class="btn btn-ghost btn-xs btn-circle text-base-content/70"
        aria-label="Actualisation automatique"
        :aria-checked="enabled"
        @click="enabled = !enabled"
      >
        <i class="ph" :class="enabled ? 'ph-arrows-clockwise' : 'ph-pause'" aria-hidden="true"></i>
      </button>
    </div>
  </div>
</template>
