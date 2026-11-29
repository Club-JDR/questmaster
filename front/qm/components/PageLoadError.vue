<script setup lang="ts">
/**
 * Shown in place of a page whose code could not be loaded: a tab opened before a
 * deploy asking for a bundle that is gone, or no network (said so, and loaded
 * again when it is back). Reloading is a full load, which also fetches the
 * current version of the app.
 */
import ErrorState from "@shared/components/ErrorState.vue";

defineProps<{ target: string }>();
</script>

<template>
  <ErrorState kind="stale" :reload-href="target" />
</template>
