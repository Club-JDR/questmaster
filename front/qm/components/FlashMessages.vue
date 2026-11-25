<script setup lang="ts">
/**
 * Messages queued for the page being entered (`flashOnNextPage`) or to show at
 * once (`flashNow`, kept in view wherever the page is scrolled): dismissible, gone
 * once the visitor moves to another page.
 */
import { onBeforeUnmount, ref } from "vue";
import { START_LOCATION, useRouter } from "vue-router";

import { onFlashNow, takePendingFlashes, type Flash } from "../flash";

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

const shown = ref<ReturnType<typeof styled>>([]);
// Whether one of them came while the visitor was on the page, maybe far down.
const pinned = ref(false);

const stopNow = onFlashNow((flash) => {
  pinned.value = true;
  // A failing poll or render repeats itself: say it once.
  if (shown.value.some(({ message }) => message === flash.message)) return;
  shown.value = [...shown.value, ...styled([flash])];
});

// The first navigation counts (a refused login comes back on a page load): the app
// mounts before it ends.
const stop = useRouter().afterEach((to, from, failure) => {
  if (failure) return;
  if (from !== START_LOCATION && to.path === from.path) return;
  shown.value = styled(takePendingFlashes());
  pinned.value = false;
});
onBeforeUnmount(() => {
  stop();
  stopNow();
});

function dismiss(id: number): void {
  shown.value = shown.value.filter((flash) => flash.id !== id);
}
</script>

<template>
  <div
    v-if="shown.length"
    class="container mx-auto px-4 pt-4 space-y-2"
    :class="{ 'flash-pinned sticky top-16 sm:top-20 z-40': pinned }"
  >
    <div v-for="flash in shown" :key="flash.id" role="alert" class="alert" :class="flash.alert">
      <i class="ph text-lg" :class="flash.icon" aria-hidden="true"></i>
      <span>
        {{ flash.message }}
        <a v-if="flash.link" class="link font-semibold" :href="flash.link.href">{{ flash.link.label }}</a>
      </span>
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
