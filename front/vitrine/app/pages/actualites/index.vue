<script setup lang="ts">
/** The news list, a page of articles at a time (`?page=`). */
import type { Site } from "~/composables/usePublicApi";

const route = useRoute();
const page = computed(() => pageFrom(route.query.page));
const { data, error } = await usePublicApi<Site["PublicPostList"]>(() =>
  page.value > 1 ? `/public/posts/?page=${page.value}` : "/public/posts/",
);
if (error.value) await answerMissing(error.value);

const pages = computed(() => data.value?.pages ?? 1);
const pagePath = (n: number) => (n > 1 ? `/actualites/?page=${n}` : "/actualites/");
const siteUrl = useRuntimeConfig().public.siteUrl;

useSiteSeo(() => ({
  title: page.value > 1 ? `Actualités, page ${page.value}` : "Actualités",
  description: "Les actualités du Club JDR : vie de l'association, événements et nouveautés.",
  path: pagePath(page.value),
}));
useHead({
  link: () => [
    ...(page.value > 1
      ? [{ rel: "prev" as const, href: `${siteUrl}${pagePath(page.value - 1)}` }]
      : []),
    ...(page.value < pages.value
      ? [{ rel: "next" as const, href: `${siteUrl}${pagePath(page.value + 1)}` }]
      : []),
  ],
});

// Another page of the same route: no page change for the router (no scroll, no focus
// move, nothing announced), and the clicked link may be gone. Done here once it loaded.
const list = ref<HTMLElement | null>(null);
let shownPage = data.value?.page;
watch(
  () => data.value?.page,
  (shown) => {
    // Undefined while the next page loads (a new fetch key).
    if (shown === undefined || shown === shownPage) return;
    shownPage = shown;
    void nextTick(() => {
      list.value?.focus({ preventScroll: true });
      list.value?.scrollIntoView({ block: "start" });
      const region = document.getElementById("annonce-route");
      if (region) region.textContent = `Actualités, page ${shown} sur ${pages.value}`;
    });
  },
);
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
    <section ref="list" class="card panneau" aria-label="Liste des actualités" tabindex="-1">
      <template v-if="data?.items.length">
        <PostTiles :posts="data.items" :level="2" />
        <nav v-if="pages > 1" class="pager" aria-label="Pages des actualités">
          <NuxtLink
            v-if="page > 1"
            class="btn btn-sm btn-contour"
            :to="pagePath(page - 1)"
            rel="prev"
          >
            Plus récentes
          </NuxtLink>
          <span class="pager-position">Page {{ page }} sur {{ pages }}</span>
          <NuxtLink
            v-if="page < pages"
            class="btn btn-sm btn-contour"
            :to="pagePath(page + 1)"
            rel="next"
          >
            Plus anciennes
          </NuxtLink>
        </nav>
      </template>
      <p v-else class="vide">Les premières actualités du nouveau site arrivent bientôt.</p>
    </section>
  </div>

  <div class="fenetre" aria-hidden="true" />
</template>
