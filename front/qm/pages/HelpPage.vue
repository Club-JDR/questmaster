<script setup lang="ts">
/**
 * The help centre (`/aide/`): public. A search over the club's FAQ and QuestMaster's guide
 * (`GET /help/search/`, `?q=` in the address), else the articles put forward, then every article
 * by source and category. A question nothing answers, once typing stopped, is kept for the
 * admins without a name (`record=1`).
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import StaleToast from "../components/StaleToast.vue";
import HelpArticleItem from "../components/help/HelpArticleItem.vue";
import { groupArticles, HELP_SEARCH_MIN_LENGTH } from "../help";

/** Typing stops this long before the search runs. */
const SEARCH_DELAY_MS = 400;

const route = useRoute();
const router = useRouter();

const index = useResource(() => apiGet("/help/"), { key: () => "help index" });
const groups = computed(() => groupArticles(index.data.value?.articles ?? []));
const featured = computed(() => {
  const articles = index.data.value?.articles ?? [];
  return (index.data.value?.featured ?? [])
    .map((slug) => articles.find((article) => article.slug === slug))
    .filter((article) => article !== undefined);
});

const typed = ref(typeof route.query.q === "string" ? route.query.q : "");
/** The question searched (the address's `q`), once typing stopped. */
const question = computed(() => (typeof route.query.q === "string" ? route.query.q.trim() : ""));
const searching = computed(() => question.value.length >= HELP_SEARCH_MIN_LENGTH);

const results = useResource(
  () => apiGet("/help/search/", {}, { q: question.value, record: "1" }),
  { immediate: false },
);
watch(
  question,
  (value) => {
    if (value.length >= HELP_SEARCH_MIN_LENGTH) void results.load();
  },
  { immediate: true },
);

let timer: ReturnType<typeof setTimeout> | undefined;
watch(typed, (value) => {
  clearTimeout(timer);
  timer = setTimeout(() => {
    const q = value.trim();
    void router.replace({ query: q ? { q } : {} });
  }, SEARCH_DELAY_MS);
});
onBeforeUnmount(() => clearTimeout(timer));

const count = computed(() => {
  if (!searching.value || results.state.value !== "ready") return "";
  const found = results.data.value?.length ?? 0;
  if (!found) return `Aucune réponse à « ${question.value} ».`;
  return found === 1 ? "1 réponse." : `${found} réponses.`;
});
</script>

<template>
  <div class="max-w-3xl mx-auto space-y-6">
    <header class="text-center space-y-2 my-4">
      <h1 class="font-black text-2xl">
        <i class="ph ph-lifebuoy" aria-hidden="true"></i> Centre d'aide
      </h1>
      <p class="text-base-content/70">
        La vie du Club et le mode d'emploi de QuestMaster, au même endroit. Sur Discord, tapez
        <code>/aide</code> suivi de votre question.
      </p>
    </header>

    <div role="search" class="card bg-base-100">
      <div class="card-body p-4 sm:p-6">
        <label for="help-question" class="font-bold">Votre question</label>
        <input
          id="help-question"
          v-model="typed"
          type="search"
          class="input input-bordered w-full"
          placeholder="Ex. : un joueur ne vient pas"
          autocomplete="off"
          aria-describedby="help-question-hint"
        />
        <p id="help-question-hint" class="text-sm text-base-content/70">
          Quelques mots suffisent, les accents ne comptent pas.
        </p>
      </div>
    </div>

    <p class="sr-only" role="status" aria-live="polite">{{ count }}</p>

    <section v-if="searching" aria-labelledby="help-results-heading" class="space-y-3">
      <h2 id="help-results-heading" class="font-bold text-xl">Réponses</h2>
      <LoadStatus
        :state="results.state.value"
        :skeleton="results.data.value ? undefined : 'lines'"
        loading="Recherche…"
        failed="La recherche n'a pas abouti."
        :retry="results.load"
      />
      <template v-if="results.data.value">
        <ul v-if="results.data.value.length" class="space-y-3">
          <li v-for="article in results.data.value" :key="article.slug">
            <HelpArticleItem :article="article" with-source />
          </li>
        </ul>
        <div v-else class="alert" role="note">
          <i class="ph ph-info" aria-hidden="true"></i>
          <span>
            Aucune réponse à « {{ question }} ». Essayez d'autres mots ; la question est transmise aux admins,
            sans votre nom, pour compléter l'aide. La communauté peut aussi vous répondre sur Discord.
          </span>
        </div>
      </template>
    </section>

    <template v-else>
      <LoadStatus
        :state="index.state.value"
        :skeleton="index.data.value ? undefined : 'lines'"
        loading="Chargement de l'aide…"
        failed="Impossible de charger l'aide."
        :retry="index.load"
      />
      <section v-if="featured.length" aria-labelledby="help-featured-heading" class="space-y-3">
        <h2 id="help-featured-heading" class="font-bold text-xl">Questions fréquentes</h2>
        <ul class="space-y-3">
          <li v-for="article in featured" :key="article.slug">
            <HelpArticleItem :article="article" with-source />
          </li>
        </ul>
      </section>

      <section
        v-for="group in groups"
        :key="group.source"
        :aria-labelledby="`help-${group.source}-heading`"
        class="space-y-4"
      >
        <h2 :id="`help-${group.source}-heading`" class="font-bold text-xl">{{ group.label }}</h2>
        <div v-for="category in group.categories" :key="category.name" class="space-y-2">
          <h3 class="font-bold">{{ category.name }}</h3>
          <ul class="space-y-1">
            <li v-for="article in category.articles" :key="article.slug">
              <RouterLink :to="`/aide/${article.slug}/`" class="link link-hover">{{ article.title }}</RouterLink>
            </li>
          </ul>
        </div>
      </section>

      <p class="text-sm text-base-content/70">
        Les commandes du bot sont expliquées sur la page
        <RouterLink to="/aide/commandes-discord/" class="link">Commandes Discord</RouterLink>.
      </p>
    </template>
    <StaleToast :stale="index.stale.value" />
  </div>
</template>
