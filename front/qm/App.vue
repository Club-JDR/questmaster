<script setup lang="ts">
/** The page shell: backdrop, skip link, header, main, footer. */
import { computed, defineAsyncComponent, onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";

import { useSession } from "@shared/composables/useSession";
import { frontConfig } from "@shared/config";

import AdminShell from "./components/admin/AdminShell.vue";
import AppBackdrop from "./components/AppBackdrop.vue";
import AppHeader from "./components/AppHeader.vue";
import EventBanner from "./components/EventBanner.vue";
import FlashMessages from "./components/FlashMessages.vue";
import PageLoadError from "./components/PageLoadError.vue";
import UnsavedDialog from "./components/UnsavedDialog.vue";
import ViewAsBanner from "./components/ViewAsBanner.vue";

// Out of the first load: only members with unseen kudos get it.
const KudosToasts = defineAsyncComponent(() => import("./components/KudosToasts.vue"));

const config = frontConfig();
const { session } = useSession();
/** Not while an admin views the site as the member: their toasts stay theirs. */
const kudosWaiting = computed(
  () => !session.user?.impersonator && (session.user?.unseen_kudos ?? 0) > 0,
);
const announcement = ref("");

// The page whose code could not be loaded, until another one is reached.
const failedPage = ref<string | null>(null);
const router = useRouter();
const stops = [
  router.onError((error, to) => {
    console.error(`Page ${to.fullPath} failed to load`, error);
    failedPage.value = to.fullPath;
  }),
  router.afterEach((_to, _from, failure) => {
    if (!failure) failedPage.value = null;
  }),
];
onBeforeUnmount(() => stops.forEach((stop) => stop()));

/** Write to the polite live region (route changes, see @shared/a11y). */
function announce(message: string): void {
  // Clear first so the same message twice is announced twice.
  announcement.value = "";
  requestAnimationFrame(() => (announcement.value = message));
}

defineExpose({ announce });
</script>

<template>
  <AppBackdrop />
  <a
    href="#main-content"
    class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] btn btn-primary btn-sm"
  >
    Aller au contenu principal
  </a>
  <AppHeader />
  <EventBanner />
  <ViewAsBanner />
  <FlashMessages />
  <KudosToasts v-if="kudosWaiting" />
  <main id="main-content" tabindex="-1" class="container mx-auto p-4 min-h-screen">
    <PageLoadError v-if="failedPage" :target="failedPage" />
    <RouterView v-else v-slot="{ Component, route }">
      <AdminShell v-if="route.meta.admin">
        <component :is="Component" />
      </AdminShell>
      <component :is="Component" v-else />
    </RouterView>
    <footer class="text-center mt-10 py-4">
      <p class="text-base-content/70">
        <strong>QuestMaster {{ config.version }}</strong> ·
        <a class="link link-hover" :href="`${config.siteUrl}/`"
          >Site du club <i class="ph-bold ph-arrow-up-right" aria-hidden="true"></i
          ><span class="sr-only">(autre site)</span></a
        ><br />
        <a
          class="link link-hover"
          href="https://github.com/club-jdr/questmaster"
          target="_blank"
          rel="noopener noreferrer"
          aria-label="QuestMaster sur GitHub (nouvel onglet)"
        >
          <i class="ph ph-github-logo" aria-hidden="true"></i>
        </a>
      </p>
    </footer>
  </main>
  <UnsavedDialog />
  <div class="sr-only" role="status" aria-live="polite" aria-atomic="true">{{ announcement }}</div>
</template>
