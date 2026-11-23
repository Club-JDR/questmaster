<script setup lang="ts">
/** A news article (Flask `post.j2`): title, excerpt, byline, cover, body, related articles. */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ post: Site["PublicPost"] }>();
const followLink = useProseLinks();
</script>

<template>
  <article>
    <section class="fen-titre" aria-labelledby="titre">
      <div class="conteneur">
        <nav class="breadcrumbs fil" aria-label="Fil d'Ariane">
          <ol>
            <li><NuxtLink class="link" to="/">Accueil</NuxtLink></li>
            <li><NuxtLink class="link" to="/actualites/">Actualités</NuxtLink></li>
            <li aria-current="page">{{ post.title }}</li>
          </ol>
        </nav>
        <h1 id="titre">{{ post.title }}</h1>
        <p v-if="post.excerpt" class="chapo">{{ post.excerpt }}</p>
      </div>
    </section>

    <div class="fenetre" aria-hidden="true" />

    <div class="conteneur">
      <div class="card panneau">
        <div class="article">
          <p class="article-meta">
            <span v-if="post.author">Par {{ post.author }}</span>
            <time v-if="post.published_at" :datetime="isoDay(post.published_at)">{{
              dateFr(post.published_at)
            }}</time>
            <span v-else>Non publiée</span>
          </p>
          <CoverImage v-if="post.cover" :image="post.cover" />
          <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
          <div class="prose" @click="followLink" v-html="post.body_html" />
        </div>
      </div>
    </div>
  </article>

  <section v-if="post.related.length" class="adhesion" aria-labelledby="a-lire-titre">
    <div class="encart">
      <h2 id="a-lire-titre">À lire aussi</h2>
      <PostTiles :posts="post.related" :excerpts="false" />
    </div>
  </section>
  <div v-else class="fenetre" aria-hidden="true" />
</template>
