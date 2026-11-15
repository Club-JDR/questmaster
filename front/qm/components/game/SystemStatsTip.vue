<script setup lang="ts">
/**
 * A tooltip body with someone's experience on the game's system (GM and
 * player avatars). Real DOM text, so screen readers get it from the focused
 * avatar without a copy; `align` pins an edge avatar's tooltip inward.
 */
defineProps<{
  systemName: string;
  lines: string[];
  title?: string;
  align?: "start" | "end";
}>();

const ALIGN = {
  start: "left-0 [--tt-trans:0]",
  end: "left-auto right-0 [--tt-trans:0]",
};
</script>

<template>
  <div class="tooltip-content text-left" :class="align ? ALIGN[align] : ''">
    <span v-if="title" class="block font-semibold" aria-hidden="true">{{ title }}</span>
    <span class="block">Sur {{ systemName }} :</span>
    <span v-for="line in lines" :key="line" class="block">· {{ line }}</span>
  </div>
</template>
