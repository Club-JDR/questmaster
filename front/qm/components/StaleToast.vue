<script setup lang="ts">
/** Tells, on screen and to screen readers, that the data can no longer be refreshed. */
defineProps<{ stale: boolean }>();

const TEXT = "Connexion perdue — données figées";
</script>

<template>
  <!-- Always rendered: a live region inserted with its text is often not announced. -->
  <p role="status" class="sr-only">{{ stale ? TEXT : "" }}</p>
  <div v-if="stale" class="toast toast-end toast-bottom z-50" aria-hidden="true">
    <div class="alert alert-warning shadow-lg py-2 px-3 text-sm gap-2">
      <i class="ph ph-wifi-slash"></i>
      <span>{{ TEXT }}</span>
    </div>
  </div>
</template>
