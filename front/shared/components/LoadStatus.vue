<script setup lang="ts">
/**
 * What a page shows while its data is not ready: a status message while
 * loading (with `skeleton`, the shape of what comes, the message kept for screen
 * readers), an error (`ErrorState.vue`) when it is missing, refused or failed.
 * Renders nothing once ready. A page whose shape no `PageSkeleton` kind draws
 * gives its own in the `skeleton` slot (hidden from assistive tech and, at
 * first, from sight).
 *
 * The error sits under the page's own title, or, with `page`, stands for the
 * page (its `h1`: for a page whose title comes from the data). `retry` loads
 * again in place (the resource's `load`); the `actions` slot replaces the
 * error's buttons.
 */
import { computed, defineAsyncComponent } from "vue";

import type { LoadState } from "../composables/useResource";
import { asTitle, ERROR_WORDS, MISSING_RESOURCE, TRY_AGAIN, type ErrorKind } from "../errorStates";
import ErrorState from "./ErrorState.vue";
import type { SkeletonKind } from "./skeleton";

// Out of the first load (AdminShell is in it): a shape shows only after 150 ms anyway.
const PageSkeleton = defineAsyncComponent(() => import("./PageSkeleton.vue"));

const props = withDefaults(
  defineProps<{
    state: LoadState;
    /** "Chargement du classement…" */
    loading?: string;
    /** "Système introuvable." */
    notFound?: string;
    /** "Cette page n'est pas ouverte à votre compte." */
    forbidden?: string;
    /** "Impossible de charger le classement." */
    failed?: string;
    /** Only while there is nothing to show: not above the previous data. */
    skeleton?: SkeletonKind;
    /** The error stands for the page (its `h1`, the tab's title). */
    page?: boolean;
    /** Loads again in place: the resource's `load`. */
    retry?: () => unknown;
  }>(),
  {
    loading: "Chargement…",
    notFound: "Page introuvable.",
    forbidden: ERROR_WORDS.forbidden.message,
    failed: "Impossible de charger cette page.",
    skeleton: undefined,
    retry: undefined,
  },
);

interface Shown {
  kind: ErrorKind;
  title?: string;
  message: string;
  documentTitle: string;
}

const error = computed<Shown | null>(() => {
  switch (props.state) {
    case "not-found":
      return {
        kind: "not-found",
        title: asTitle(props.notFound),
        message: MISSING_RESOURCE,
        documentTitle: asTitle(props.notFound),
      };
    case "forbidden":
      return { kind: "forbidden", message: props.forbidden, documentTitle: "Accès refusé" };
    case "failed":
      return {
        kind: "failed",
        message: props.failed ? `${props.failed} ${TRY_AGAIN}` : ERROR_WORDS.failed.message,
        documentTitle: "Erreur",
      };
    default:
      return null;
  }
});
</script>

<template>
  <template v-if="state === 'loading'">
    <p role="status" :class="skeleton || $slots.skeleton ? 'sr-only' : 'text-center'">{{ loading }}</p>
    <div v-if="$slots.skeleton || skeleton" class="skeleton-page" aria-hidden="true">
      <slot name="skeleton"><PageSkeleton v-if="skeleton" :kind="skeleton" /></slot>
    </div>
  </template>
  <ErrorState
    v-else-if="error"
    :kind="error.kind"
    :title="error.title"
    :message="error.message"
    :level="page ? 'page' : 'section'"
    :document-title="page ? error.documentTitle : undefined"
    :retry="retry"
  >
    <template v-if="$slots.actions" #actions="{ size }">
      <slot name="actions" :size="size" />
    </template>
  </ErrorState>
</template>
