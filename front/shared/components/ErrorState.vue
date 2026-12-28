<script setup lang="ts">
/**
 * An error page, or the part of a page that could not be shown: a drawing, a
 * badge ("Erreur 404"), a title in the club's tone, what happened and what to do
 * (`errorStates.ts`). `level="page"` stands for the page (its `h1`, focused when
 * it replaces a page reached by a link; `documentTitle` names the tab while
 * shown); `level="section"` sits under the page's own title (an `h2`, announced
 * as an alert).
 *
 * The default actions: try again (`retry`, or reload the page), reload a new
 * version (`reloadHref`), back to the home page and to the previous page. The
 * `actions` slot replaces them, with the buttons' size class. A failure while
 * the device is offline says so, and tries again when the network is back.
 * The drawing (`ErrorIllustration.vue`) is loaded apart, ahead of time.
 */
import {
  type Component,
  computed,
  defineAsyncComponent,
  inject,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  useTemplateRef,
} from "vue";
import { routerKey, RouterLink } from "vue-router";

import { hasNavigated, pageTitle } from "../a11y";
import { ERROR_WORDS, shownKind, type ErrorKind } from "../errorStates";

// The drawing is out of the first load (this component is in it: it must show
// offline), fetched once the browser is idle so that it is there when needed;
// without it (offline before that), the page has no drawing.
const loadIllustration = () => import("./ErrorIllustration.vue");
const ErrorIllustration = defineAsyncComponent<Component>(() =>
  loadIllustration().then(
    (module) => module.default,
    () => ({ render: () => null }),
  ),
);
if (typeof window !== "undefined") {
  const idle = window.requestIdleCallback ?? ((run: () => void) => window.setTimeout(run, 2000));
  idle(() => void loadIllustration().catch(() => undefined));
}

const props = withDefaults(
  defineProps<{
    kind: ErrorKind;
    title?: string;
    message?: string;
    level?: "page" | "section";
    /** The tab's title while the error is shown ("Annonce introuvable"). */
    documentTitle?: string;
    /** Loads again in place; without it, "try again" reloads the page. */
    retry?: () => unknown;
    /** Where a new version is loaded from (a full load), the current address by default. */
    reloadHref?: string;
  }>(),
  {
    title: undefined,
    message: undefined,
    level: "page",
    documentTitle: undefined,
    retry: undefined,
    reloadHref: undefined,
  },
);

// Outside a router (the public site, some tests), plain links.
const router = inject(routerKey, null);
const headingId = useId();
const heading = useTemplateRef<HTMLElement>("heading");

const online = ref(typeof navigator === "undefined" || navigator.onLine);
const shown = computed(() => shownKind(props.kind, online.value));
const words = computed(() => {
  const defaults = ERROR_WORDS[shown.value];
  // Offline: the page's own words would blame the wrong thing.
  if (shown.value !== props.kind) return defaults;
  return { ...defaults, title: props.title ?? defaults.title, message: props.message ?? defaults.message };
});
const size = computed(() => (props.level === "section" ? "btn-sm" : ""));
const reloads = computed(() => shown.value === "failed" || shown.value === "offline" || shown.value === "stale");
const goesBack = computed(
  () => !!router && !reloads.value && typeof window !== "undefined" && !!window.history.state?.back,
);

/** Try again: in place when the page can, else a full load. */
function tryAgain(): void {
  if (props.retry && props.kind !== "stale") {
    void props.retry();
    return;
  }
  if (props.reloadHref) window.location.assign(props.reloadHref);
  else window.location.reload();
}

function wentOnline(): void {
  const wasOffline = shown.value === "offline" && props.kind !== "offline";
  online.value = true;
  if (wasOffline) tryAgain();
}

function wentOffline(): void {
  online.value = false;
}

let titleSet: string | null = null;

onMounted(() => {
  window.addEventListener("online", wentOnline);
  window.addEventListener("offline", wentOffline);
  if (props.level !== "page") return;
  if (props.documentTitle) {
    titleSet = pageTitle(props.documentTitle);
    document.title = titleSet;
  }
  if (hasNavigated()) heading.value?.focus({ preventScroll: true });
});

onBeforeUnmount(() => {
  window.removeEventListener("online", wentOnline);
  window.removeEventListener("offline", wentOffline);
  // Unless the page or the next one named the tab already.
  if (titleSet && document.title === titleSet) {
    document.title = pageTitle(router?.currentRoute.value.meta.title as string | undefined);
  }
});
</script>

<template>
  <section
    class="card bg-base-100"
    :class="level === 'page' ? 'max-w-2xl mx-auto my-6' : 'my-4'"
    :role="level === 'section' ? 'alert' : undefined"
    :aria-labelledby="headingId"
    :data-error="shown"
  >
    <div
      class="card-body"
      :class="
        level === 'page'
          ? 'items-center text-center gap-4 p-6 sm:p-10'
          : 'flex-col sm:flex-row items-center gap-4 sm:gap-6 p-4 sm:p-6'
      "
    >
      <ErrorIllustration :kind="shown" :class="level === 'page' ? 'max-w-xs' : 'max-w-32 sm:max-w-36 shrink-0'" />
      <div class="flex flex-col gap-3" :class="level === 'page' ? 'items-center' : 'items-center sm:items-start text-center sm:text-left flex-1'">
        <p class="badge badge-primary font-bold uppercase tracking-wider" :class="{ 'badge-sm': level === 'section' }">
          {{ words.badge }}
        </p>
        <h1
          v-if="level === 'page'"
          :id="headingId"
          ref="heading"
          tabindex="-1"
          class="text-3xl sm:text-4xl font-black text-balance"
        >
          {{ words.title }}
        </h1>
        <h2 v-else :id="headingId" class="text-xl font-bold text-balance">{{ words.title }}</h2>
        <p class="max-w-prose text-base-content/80">{{ words.message }}</p>
        <slot />
        <div class="flex flex-wrap gap-2 mt-1" :class="level === 'page' ? 'justify-center' : 'justify-center sm:justify-start'">
          <slot name="actions" :size="size">
            <template v-if="reloads">
              <a v-if="shown === 'stale'" class="btn btn-primary" :class="size" :href="reloadHref ?? ''">
                <i class="ph-bold ph-arrow-clockwise" aria-hidden="true"></i> Recharger la page
              </a>
              <button v-else type="button" class="btn btn-primary" :class="size" @click="tryAgain">
                <i class="ph-bold ph-arrow-clockwise" aria-hidden="true"></i>
                {{ retry ? "Réessayer" : "Recharger la page" }}
              </button>
            </template>
            <template v-else>
              <RouterLink v-if="router" to="/" class="btn btn-primary" :class="size">
                <i class="ph-bold ph-house" aria-hidden="true"></i> Revenir à l'accueil
              </RouterLink>
              <a v-else href="/" class="btn btn-primary" :class="size">
                <i class="ph-bold ph-house" aria-hidden="true"></i> Revenir à l'accueil
              </a>
              <button v-if="goesBack" type="button" class="btn btn-ghost" :class="size" @click="router?.back()">
                <i class="ph-bold ph-arrow-left" aria-hidden="true"></i> Revenir à la page précédente
              </button>
            </template>
          </slot>
        </div>
      </div>
    </div>
  </section>
</template>
