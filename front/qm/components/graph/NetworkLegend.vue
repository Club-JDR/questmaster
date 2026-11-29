<script setup lang="ts">
/**
 * The legend of a network graph: a GM's tie in the campaign blue (an arrow
 * towards the player where the graph draws one), table-mates in the one-shot
 * green. The same colours as the graph's lines.
 */
defineProps<{ arrows: boolean }>();
</script>

<template>
  <span class="flex flex-wrap items-center gap-x-5 gap-y-1">
    <span class="flex items-center gap-1.5">
      <svg width="34" height="10" viewBox="0 0 34 10" aria-hidden="true">
        <line x1="1" y1="5" :x2="arrows ? 26 : 33" y2="5" stroke-width="2.5" stroke-linecap="round" class="legend-gm" />
        <path v-if="arrows" d="M24 0 L33 5 L24 10 z" class="legend-gm-fill" />
      </svg>
      {{ arrows ? "MJ → joueur·euse de sa table" : "Un·e MJ et un·e joueur·euse de sa table" }}
    </span>
    <span class="flex items-center gap-1.5">
      <svg width="34" height="10" viewBox="0 0 34 10" aria-hidden="true">
        <line x1="1" y1="5" x2="33" y2="5" stroke-width="2.5" stroke-linecap="round" class="legend-mate" />
      </svg>
      Joueur·euses d'une même partie
    </span>
    <slot />
  </span>
</template>

<style scoped>
/* Accent shades: 3:1 against the card in both themes (WCAG 1.4.11). */
.legend-gm {
  stroke: var(--color-campaign-accent);
}
.legend-gm-fill {
  fill: var(--color-campaign-accent);
}
.legend-mate {
  stroke: var(--color-oneshot-accent);
}
</style>
