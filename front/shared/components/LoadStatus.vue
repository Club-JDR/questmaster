<script setup lang="ts">
/**
 * What a page shows while its data is not ready: a status message while
 * loading (with `skeleton`, the shape of what comes, the message kept for screen
 * readers), an alert when it is missing or failed. Renders nothing once ready.
 */
import type { LoadState } from "../composables/useResource";
import PageSkeleton from "./PageSkeleton.vue";
import type { SkeletonKind } from "./skeleton";

withDefaults(
  defineProps<{
    state: LoadState;
    /** "Chargement du classement…" */
    loading?: string;
    /** "Système introuvable." */
    notFound?: string;
    /** "Impossible de charger le classement." */
    failed?: string;
    /** Only while there is nothing to show: not above the previous data. */
    skeleton?: SkeletonKind;
  }>(),
  {
    loading: "Chargement…",
    notFound: "Page introuvable.",
    failed: "Impossible de charger cette page.",
    skeleton: undefined,
  },
);
</script>

<template>
  <template v-if="state === 'loading'">
    <p role="status" :class="skeleton ? 'sr-only' : 'text-center'">{{ loading }}</p>
    <PageSkeleton v-if="skeleton" :kind="skeleton" />
  </template>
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
