<script setup lang="ts">
/**
 * What a page shows while its data is not ready: a status message while
 * loading, an alert when it is missing or failed. Renders nothing once ready.
 */
import type { LoadState } from "../composables/useResource";

withDefaults(
  defineProps<{
    state: LoadState;
    /** "Chargement du classement…" */
    loading?: string;
    /** "Système introuvable." */
    notFound?: string;
    /** "Impossible de charger le classement." */
    failed?: string;
  }>(),
  {
    loading: "Chargement…",
    notFound: "Page introuvable.",
    failed: "Impossible de charger cette page.",
  },
);
</script>

<template>
  <p v-if="state === 'loading'" role="status" class="text-center">{{ loading }}</p>
  <div v-else-if="state === 'not-found'" role="alert" class="alert alert-warning">
    <i class="ph ph-warning text-lg" aria-hidden="true"></i>
    <span
      ><slot name="not-found">{{ notFound }}</slot></span
    >
  </div>
  <div v-else-if="state === 'failed'" role="alert" class="alert alert-error">
    <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
    <span>{{ failed }} Réessayez dans un instant.</span>
  </div>
</template>
