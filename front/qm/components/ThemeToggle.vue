<script setup lang="ts">
/**
 * Light/dark switch, compatible with the Jinja pages' theme-change toggle:
 * same `theme` key in localStorage, same `data-theme` on <html>.
 */
import { ref } from "vue";

const STORAGE_KEY = "theme";
const dark = ref(document.documentElement.dataset.theme === "dark");

function apply(event: Event): void {
  const theme = (event.target as HTMLInputElement).checked ? "dark" : "light";
  dark.value = theme === "dark";
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Storage blocked (private mode): the choice lasts for this page only.
  }
}
</script>

<template>
  <label class="flex cursor-pointer items-center gap-1" aria-label="Basculer le thème clair/sombre">
    <i class="ph ph-sun text-lg max-sm:hidden" aria-hidden="true"></i>
    <input
      type="checkbox"
      value="dark"
      class="toggle toggle-sm theme-controller"
      :checked="dark"
      @change="apply"
    />
    <i class="ph ph-moon text-lg max-sm:hidden" aria-hidden="true"></i>
  </label>
</template>
