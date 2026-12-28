<script setup lang="ts">
/**
 * A player's tooltip on the roster: their name, their tier and sessions on the game's
 * system on QM, then the RPG experience they declare when their profile shows it. Real DOM
 * text, so screen readers get it from the focused avatar; `align` pins an edge avatar's
 * tooltip inward.
 */
import { EXPERIENCE_LEVELS } from "../../profileFacts";

defineProps<{
  name: string;
  lines: string[];
  /** Their declared level (`EXPERIENCE_LEVELS`), only when their profile shows it. */
  declared?: number;
  align?: "start" | "end";
}>();

const ALIGN = {
  start: "left-0 [--tt-trans:0]",
  end: "left-auto right-0 [--tt-trans:0]",
};
</script>

<template>
  <div class="tooltip-content w-56 text-left" :class="align ? ALIGN[align] : ''">
    <span class="block font-semibold" aria-hidden="true">{{ name }}</span>
    <span v-for="line in lines" :key="line" class="block">{{ line }}</span>
    <span v-if="declared" class="block mt-1 pt-1 border-t border-current/30">
      Expérience JDR déclarée : {{ EXPERIENCE_LEVELS[declared] }}
    </span>
  </div>
</template>
