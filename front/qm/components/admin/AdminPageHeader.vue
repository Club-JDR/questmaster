<script setup lang="ts">
/** An admin page's title row (`ui.header`): the title, and its actions in the slot. */
defineProps<{ title: string; icon: string }>();
</script>

<template>
  <div class="flex items-center justify-between mb-4 gap-2 flex-wrap">
    <h1 class="text-2xl font-black flex items-center gap-2">
      <i class="ph" :class="icon" aria-hidden="true"></i> {{ title }}
    </h1>
    <div v-if="$slots.default" class="flex items-center gap-2 flex-wrap">
      <slot></slot>
    </div>
  </div>
</template>
