<script setup lang="ts">
/**
 * The foot of an item card (charte, « Carte d'un élément »): « Détails et
 * journal (n) » on its left, unfolding the panel the card draws under its foot
 * (`controls`). One shape for the todo, the projects and the decisions.
 */
const open = defineModel<boolean>({ default: false });
defineProps<{ controls: string; count?: number; label?: string }>();
</script>

<template>
  <button
    type="button"
    class="btn btn-sm btn-ghost gap-1"
    :aria-expanded="open"
    :aria-controls="controls"
    data-details-toggle
    @click="open = !open"
  >
    <i class="ph" :class="open ? 'ph-caret-up' : 'ph-caret-down'" aria-hidden="true"></i>
    {{ label ?? "Détails et journal" }}<template v-if="count !== undefined"> ({{ count }})</template>
  </button>
</template>
