<script setup lang="ts">
/**
 * The × of the app (charte, « Boutons et icônes »): one shape, ghost and
 * square. 32 px closes a message, a panel or a tour; `compact` (24 px) takes
 * an item out of a row or a chip. Its `label` names what it does (« Fermer »
 * by default, « Retirer X » for an item), read out and shown as its tooltip.
 * The caller's attributes (`@click`, `disabled`, a colour) pass through.
 */
withDefaults(defineProps<{ label?: string; compact?: boolean }>(), { label: "Fermer", compact: false });
</script>

<template>
  <button
    type="button"
    class="btn btn-ghost btn-square"
    :class="compact ? 'btn-xs' : 'btn-sm'"
    :aria-label="label"
    :title="label"
  >
    <i class="ph ph-x" aria-hidden="true"></i>
  </button>
</template>
