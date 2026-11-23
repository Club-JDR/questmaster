<script setup lang="ts">
/** Stop or start a page's background refresh, and what it is doing (`StaleToast.vue` announces its failures). */
import { computed } from "vue";

import type { AutoRefreshState } from "@shared/composables/useAutoRefresh";

const props = defineProps<{ state: AutoRefreshState; everyMs: number }>();
const enabled = defineModel<boolean>({ required: true });

const TEXTS = {
  off: "arrêtée",
  held: "en attente, vous êtes sur la liste",
  failing: "connexion perdue",
};
const text = computed(() =>
  props.state === "on" ? `toutes les ${props.everyMs / 1000} secondes` : TEXTS[props.state],
);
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
