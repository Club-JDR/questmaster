<script setup lang="ts">
/**
 * What a page shows while its data is not ready: a status message while
 * loading (with `skeleton`, the shape of what comes, the message kept for screen
 * readers), an alert when it is missing or failed. Renders nothing once ready.
 * A page whose shape no `PageSkeleton` kind draws gives its own in the
 * `skeleton` slot (hidden from assistive tech and, at first, from sight).
 */
import { defineAsyncComponent } from "vue";

import type { LoadState } from "../composables/useResource";
import type { SkeletonKind } from "./skeleton";

// Out of the first load (AdminShell is in it): a shape shows only after 150 ms anyway.
const PageSkeleton = defineAsyncComponent(() => import("./PageSkeleton.vue"));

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
    <p role="status" :class="skeleton || $slots.skeleton ? 'sr-only' : 'text-center'">{{ loading }}</p>
    <div v-if="$slots.skeleton || skeleton" class="skeleton-page" aria-hidden="true">
      <slot name="skeleton"><PageSkeleton v-if="skeleton" :kind="skeleton" /></slot>
    </div>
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
