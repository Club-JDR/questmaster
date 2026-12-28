<script setup lang="ts">
/**
 * What an empty list says (charte, « États vides »), in one of two shapes. A
 * page's list or a table: centred, its phrase in bold, an icon in a disc if
 * any, a hint to get out of it and an action (the default slot) if there is
 * one. A card's section (`section`): one short line at 70 %, aligned on its
 * heading. The caller's attributes (`v-if`, a margin, `role="status"` where a
 * search empties it) land on its root.
 */
defineProps<{ text: string; hint?: string; icon?: string; section?: boolean }>();
</script>

<template>
  <p v-if="section" class="text-sm text-base-content/70" data-empty>{{ text }}</p>
  <div v-else class="flex flex-col items-center gap-2 py-6 text-center" data-empty>
    <i v-if="icon" class="ph text-2xl stat-icon" :class="icon" aria-hidden="true"></i>
    <p class="font-bold">{{ text }}</p>
    <p v-if="hint" class="text-sm text-base-content/70">{{ hint }}</p>
    <slot />
  </div>
</template>
