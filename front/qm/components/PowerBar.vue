<script setup lang="ts">
/**
 * The header's quick search: a field-like button (also Ctrl+K / ⌘K anywhere)
 * opening `PowerBarDialog.vue`, loaded the first time (it stays out of the
 * first page load).
 */
import { defineAsyncComponent, onBeforeUnmount, onMounted, ref } from "vue";

const PowerBarDialog = defineAsyncComponent(() => import("./PowerBarDialog.vue"));

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
const shortcut = isMac ? "⌘ K" : "Ctrl K";

const open = ref(false);
/** Mounted at the first opening, then kept (its state starts over at each one). */
const started = ref(false);

function openSearch(): void {
  started.value = true;
  open.value = true;
}

function onShortcut(event: KeyboardEvent): void {
  if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== "k") return;
  event.preventDefault();
  if (!open.value) openSearch();
}
onMounted(() => document.addEventListener("keydown", onShortcut));
onBeforeUnmount(() => document.removeEventListener("keydown", onShortcut));
</script>

<template>
  <button
    id="powerbarTrigger"
    type="button"
    data-tour="nav-search"
    class="btn btn-sm btn-ghost border border-base-content/25 bg-base-content/5 font-normal text-base-content/80 gap-2 max-lg:btn-square lg:w-60 lg:justify-start"
    aria-haspopup="dialog"
    :aria-keyshortcuts="isMac ? 'Meta+K' : 'Control+K'"
    @click="openSearch"
  >
    <i class="ph ph-magnifying-glass text-lg" aria-hidden="true"></i>
    <span class="max-lg:sr-only grow text-left">Recherche rapide</span>
    <kbd class="kbd kbd-xs max-lg:hidden" aria-hidden="true">{{ shortcut }}</kbd>
  </button>
  <!-- In the page's theme, not the header's fixed one. -->
  <Teleport to="body">
    <PowerBarDialog v-if="started" v-model:open="open" />
  </Teleport>
</template>
