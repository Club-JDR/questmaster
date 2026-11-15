<script setup lang="ts">
/**
 * The messages a Jinja route flashed before redirecting here (base.j2's flash
 * block): shown on the page the redirect landed on, dismissible, gone once the
 * visitor moves to another page. The front's own (`flashOnNextPage`) show up
 * after the next navigation.
 */
import { onBeforeUnmount, ref } from "vue";
import { START_LOCATION, useRouter } from "vue-router";

import type { Flash } from "@shared/config";

import { takePendingFlashes } from "../flash";

const props = defineProps<{ flashes: Flash[] }>();

const STYLES: Record<string, { alert: string; icon: string }> = {
  danger: { alert: "alert-error", icon: "ph-x-circle" },
  success: { alert: "alert-success", icon: "ph-check-circle" },
  warning: { alert: "alert-warning", icon: "ph-warning" },
};
const INFO = { alert: "alert-info", icon: "ph-info" };

let nextId = 0;
function styled(flashes: Flash[]) {
  return flashes.map((flash) => ({ ...flash, id: nextId++, ...(STYLES[flash.category] ?? INFO) }));
}

const shown = ref(styled(props.flashes));

// The first navigation is the page load the messages are for (the app mounts before it).
const stop = useRouter().afterEach((to, from) => {
  if (from !== START_LOCATION && to.path !== from.path) shown.value = styled(takePendingFlashes());
});
onBeforeUnmount(stop);

function dismiss(id: number): void {
  shown.value = shown.value.filter((flash) => flash.id !== id);
}
</script>

<template>
  <div v-if="shown.length" class="container mx-auto px-4 pt-4 space-y-2">
    <div v-for="flash in shown" :key="flash.id" role="alert" class="alert" :class="flash.alert">
      <i class="ph text-lg" :class="flash.icon" aria-hidden="true"></i>
      <span>{{ flash.message }}</span>
      <button
        type="button"
        class="btn btn-sm btn-ghost btn-circle"
        aria-label="Fermer"
        @click="dismiss(flash.id)"
      >
        <i class="ph ph-x text-lg" aria-hidden="true"></i>
      </button>
    </div>
  </div>
</template>
