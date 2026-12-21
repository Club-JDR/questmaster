<script setup lang="ts">
/** What waits in an admin section or group: a count, or nothing. */
defineProps<{ count: number | null }>();
</script>

<template>
  <span v-if="count" class="badge badge-sm badge-primary ms-auto"
    >{{ count }}<span class="sr-only"> à traiter</span></span
  >
</template>
