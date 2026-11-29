<script setup lang="ts">
/**
 * The French error pages, in the site's frame, with QuestMaster's drawings.
 * Their links reload the page, leaving the error state behind.
 */
import type { NuxtError } from "#app";

import ErrorIllustration from "@shared/components/ErrorIllustration.vue";

const props = defineProps<{ error: NuxtError }>();
const notFound = computed(() => props.error.statusCode === 404);

useHead({
  titleTemplate: (title) => (title ? `${title} · ${SITE_NAME}` : SITE_NAME),
  title: () => (notFound.value ? "Page introuvable" : "Erreur"),
});
useSeoMeta({ robots: "noindex" });
</script>

<template>
  <SiteFrame>
    <section class="fen-titre" aria-labelledby="titre">
      <div class="conteneur">
        <ErrorIllustration :kind="notFound ? 'not-found' : 'failed'" class="illustration-erreur" />
        <template v-if="notFound">
          <p class="badge badge-primary etiquette">Erreur 404</p>
          <h1 id="titre">Cette page s'est perdue dans le donjon</h1>
          <p class="chapo">Le lien est peut-être ancien, ou la page a été déplacée.</p>
          <div class="actions">
            <a class="btn btn-orange" href="/">Retour à l'accueil</a>
            <a class="btn btn-contour" href="/actualites/">Voir les actualités</a>
          </div>
        </template>
        <template v-else>
          <p class="badge badge-primary etiquette">Erreur {{ error.statusCode || 500 }}</p>
          <h1 id="titre">Échec critique</h1>
          <p class="chapo">
            Le site a raté son jet de sauvegarde. Réessayez dans quelques instants.
          </p>
          <div class="actions">
            <a class="btn btn-orange" href="/">Retour à l'accueil</a>
          </div>
        </template>
      </div>
    </section>
    <div class="fenetre" aria-hidden="true" />
  </SiteFrame>
</template>
