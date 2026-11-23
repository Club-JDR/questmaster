<script setup lang="ts">
/**
 * An editable page (Flask `page.j2`): breadcrumb, title, visual, table of
 * contents on long pages, rendered body, sub-page cards. A page left empty
 * only groups its sub-pages: their cards then replace the body.
 */
import type { Site } from "~/composables/usePublicApi";

const TOC_MIN_SECTIONS = 3;

const props = defineProps<{ page: Site["PublicPage"] }>();
const followLink = useProseLinks();

const hasBody = computed(() => props.page.body_html !== "");
const image = computed(() => props.page.seo.image);
</script>

<template>
  <article>
    <section class="fen-titre" aria-labelledby="titre">
      <div class="conteneur">
        <nav class="breadcrumbs fil" aria-label="Fil d'Ariane">
          <ol>
            <li><NuxtLink class="link" to="/">Accueil</NuxtLink></li>
            <li v-if="page.parent">
              <NuxtLink class="link" :to="page.parent.path">{{ page.parent.title }}</NuxtLink>
            </li>
            <li aria-current="page">{{ page.title }}</li>
          </ol>
        </nav>
        <h1 id="titre">{{ page.title }}</h1>
      </div>
    </section>

    <div class="fenetre" aria-hidden="true" />

    <div class="conteneur">
      <div v-if="hasBody" class="card panneau">
        <div class="article">
          <CoverImage v-if="image" :image="image" />
          <nav
            v-if="page.toc.length >= TOC_MIN_SECTIONS"
            class="sommaire"
            aria-labelledby="sommaire-titre"
          >
            <p id="sommaire-titre" class="sommaire-titre">Sommaire</p>
            <ol>
              <li v-for="section in page.toc" :key="section.id">
                <a :href="`#${section.id}`">{{ section.title }}</a>
              </li>
            </ol>
          </nav>
          <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
          <div class="prose" @click="followLink" v-html="page.body_html" />
        </div>
      </div>
      <section
        v-else-if="page.subpages.length"
        class="card panneau"
        :aria-label="`Pages de la rubrique ${page.title}`"
      >
        <SubpageCards :pages="page.subpages" />
      </section>
      <div v-else class="card panneau">
        <p class="vide">Cette rubrique sera bientôt complétée.</p>
      </div>
    </div>
  </article>

  <template v-if="hasBody && page.subpages.length">
    <div class="fenetre" aria-hidden="true" />
    <section class="conteneur" aria-labelledby="sous-pages-titre">
      <div class="card panneau">
        <h2 id="sous-pages-titre">Dans cette rubrique</h2>
        <SubpageCards :pages="page.subpages" />
      </div>
    </section>
  </template>

  <div class="fenetre" aria-hidden="true" />
</template>
