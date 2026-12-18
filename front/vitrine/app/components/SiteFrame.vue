<script setup lang="ts">
/**
 * What frames every page: fixed illustration, skip link,
 * cookie banner, club header (transparent over the hero, menu at the end),
 * footer (with "Gérer les cookies"), and the live region announcing
 * client-side page changes (plugins/route-a11y). « Adhérer » goes to
 * QuestMaster's joining page, and shows only while a season is open; « Faire
 * un don », to the form set in QuestMaster's settings, if any.
 */
import ClubHeader from "@shared/components/ClubHeader.vue";

const layout = await useSiteLayout();
const route = useRoute();
const consent = useConsent();
const year = new Date().getFullYear();

// A preview (signed admin link) says so on every screen.
const apercu = computed(() => route.meta.apercu === true);

// A link followed inside an open menu leaves it open: close it on navigation.
watch(
  () => route.fullPath,
  () => {
    if (!import.meta.client) return;
    document.querySelectorAll<HTMLDetailsElement>(".club-header details[open]").forEach((d) => {
      d.removeAttribute("open");
    });
  },
);
</script>

<template>
  <div class="page">
    <div class="fond-fixe" aria-hidden="true" />
    <a
      href="#contenu"
      class="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] btn btn-primary btn-sm"
      >Aller au contenu</a
    >
    <ClientOnly><CookieBanner /></ClientOnly>
    <p v-if="apercu" class="bandeau-apercu" role="status">
      Aperçu : ce contenu n'est peut-être pas encore publié. Ce lien expire au bout d'une heure.
    </p>

    <ClubHeader home-url="/" overlay nav-position="end" logo-src="/brand/logo-256.webp">
      <template #wordmark>Club JDR</template>
      <template #nav><SiteNavLinks :layout="layout" /></template>
      <template #mobile><SiteNavLinks :layout="layout" mobile /></template>
      <template #actions>
        <a
          v-if="layout.discord_url"
          class="btn btn-sm btn-contour hidden nav:inline-flex"
          :href="layout.discord_url"
        >
          <svg
            class="ico"
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linejoin="round"
          >
            <path d="M4 5h16v11H9l-5 4z" />
          </svg>
          Discord
        </a>
        <a v-if="layout.membership" class="btn btn-sm btn-orange" :href="layout.membership.join_url">Adhérer</a>
      </template>
    </ClubHeader>

    <main id="contenu" class="contenu">
      <slot />
    </main>

    <footer id="contact" class="footer footer-center pied">
      <img src="/brand/logo-256.webp" alt="Club JDR" width="80" height="80" />
      <nav aria-label="Pied de page">
        <SiteLink class="link" to="/#club">Le club</SiteLink>
        <NuxtLink class="link" to="/actualites/">Actualités</NuxtLink>
        <NuxtLink v-for="item in layout.menu" :key="item.path" class="link" :to="item.path">
          {{ item.label }}
        </NuxtLink>
        <a v-if="layout.questmaster_url" class="link" :href="`${layout.questmaster_url}/`"
          >QuestMaster</a
        >
        <a v-if="layout.membership" class="link" :href="layout.membership.join_url">Adhérer</a>
        <a v-if="layout.donation_url" class="link" :href="layout.donation_url">Faire un don</a>
        <a v-if="layout.discord_url" class="link" :href="layout.discord_url">Discord</a>
      </nav>
      <nav aria-label="Informations légales">
        <NuxtLink class="link" to="/mentions-legales/">Mentions légales</NuxtLink>
        <NuxtLink class="link" to="/confidentialite/">Confidentialité</NuxtLink>
        <NuxtLink class="link" to="/accessibilite/">Accessibilité</NuxtLink>
        <ClientOnly v-if="consent.enabled">
          <button type="button" class="link" @click="consent.reopened.value = true">
            Gérer les cookies
          </button>
        </ClientOnly>
        <a class="link" href="mailto:contact@club-jdr.fr">contact@club-jdr.fr</a>
      </nav>
      <p>Club JDR, association loi 1901 · © {{ year }}</p>
      <p>
        Logo et illustration :
        <a class="link" href="https://www.mascaride.com/">Melchior Ascaride</a>
      </p>
    </footer>
    <p id="annonce-route" class="sr-only" aria-live="polite" aria-atomic="true" />
  </div>
</template>
