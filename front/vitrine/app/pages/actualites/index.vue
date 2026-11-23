<script setup lang="ts">
/** The news list (Flask `posts.j2`). */
import type { Site } from "~/composables/usePublicApi";

const { data, error } = await usePublicApi<Site["PublicPostList"]>("/public/posts/");
if (error.value) await answerMissing(error.value);

useSiteSeo({
  title: "Actualités",
  description: "Les actualités du Club JDR : vie de l'association, événements et nouveautés.",
});
</script>

<template>
  <section class="fen-titre" aria-labelledby="titre">
    <div class="conteneur">
      <nav class="breadcrumbs fil" aria-label="Fil d'Ariane">
        <ol>
          <li><NuxtLink class="link" to="/">Accueil</NuxtLink></li>
          <li aria-current="page">Actualités</li>
        </ol>
      </nav>
      <h1 id="titre">Actualités</h1>
      <p class="chapo">Vie de l'association, événements et nouveautés du club.</p>
    </div>
  </section>

  <div class="fenetre" aria-hidden="true" />

  <div class="conteneur">
    <section class="card panneau" aria-label="Liste des actualités">
      <PostTiles v-if="data?.items.length" :posts="data.items" />
      <p v-else class="vide">Les premières actualités du nouveau site arrivent bientôt.</p>
    </section>
  </div>

  <div class="fenetre" aria-hidden="true" />
</template>
