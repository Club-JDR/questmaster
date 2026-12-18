<script setup lang="ts">
/** The home page with the unsaved texts of an admin (QuestMaster, Site > Accueil), for an hour. */
import type { Site } from "~/composables/usePublicApi";

definePageMeta({ apercu: true });

const data = await usePreview<Site["PublicHome"]>((token) => `/public/home/preview/${token}/`);
useSiteSeo({ title: "Aperçu de l'accueil", noindex: true });
</script>

<template>
  <HomeView v-if="data" :data="data" />
</template>
