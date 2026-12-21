<script setup lang="ts">
/**
 * The help centre (`/aide/`): public. A search over the club's FAQ and QuestMaster's guide
 * (`GET /help/search/`, `?q=` in the address), else the articles put forward, then one of the three
 * guides whole (`?guide=`: the FAQ, the GMs', the admins'), by source and category. The admins'
 * guide is offered when the API sends its articles, to the admins alone. A question nothing
 * answers, once typing stopped, is kept for the admins without a name (`record=1`).
 */
import { computed, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import StaleToast from "../components/StaleToast.vue";
import HelpArticleItem from "../components/help/HelpArticleItem.vue";
import HelpSearchBox from "../components/help/HelpSearchBox.vue";
import { groupArticles, GUIDES, guideOf, HELP_SEARCH_MIN_LENGTH, type HelpGuide } from "../help";

const route = useRoute();

const index = useResource(() => apiGet("/help/"), { key: () => "help index" });

/** The guides holding articles (the admins' only reaches the admins). */
const guides = computed(() => {
  const articles = index.data.value?.articles ?? [];
  return GUIDES.filter((guide) => articles.some((article) => guideOf(article.audience) === guide.key));
});
/** The guide read (the address's `guide`), the FAQ by default. */
const guide = computed<HelpGuide>(() => {
  const asked = route.query.guide;
  return guides.value.find((g) => g.key === asked)?.key ?? "faq";
});
const groups = computed(() =>
  groupArticles((index.data.value?.articles ?? []).filter((a) => guideOf(a.audience) === guide.value)),
);
const featured = computed(() => {
  const articles = index.data.value?.articles ?? [];
  return (index.data.value?.featured ?? [])
    .map((slug) => articles.find((article) => article.slug === slug))
    .filter((article) => article !== undefined);
});

/** The question searched (the address's `q`), once typing stopped. */
const question = computed(() =>
  typeof route.query.q === "string" ? route.query.q.trim() : "",
);
const searching = computed(
  () => question.value.length >= HELP_SEARCH_MIN_LENGTH,
);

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

const count = computed(() => {
  if (!searching.value || results.state.value !== "ready") return "";
  const found = results.data.value?.length ?? 0;
  if (!found) return `Aucune réponse à « ${question.value} ».`;
  return found === 1 ? "1 réponse." : `${found} réponses.`;
});
</script>

<template>
  <div class="space-y-6">
    <header class="text-center space-y-2 my-4">
      <h1 class="text-center font-black text-2xl">
        <i class="ph ph-lifebuoy" aria-hidden="true"></i> Centre d'aide
      </h1>
      <p class="text-base-content/70">
        La vie du Club et le mode d'emploi de QuestMaster, au même endroit.
      </p>
    </header>

    <HelpSearchBox />

    <p class="sr-only" role="status" aria-live="polite">{{ count }}</p>

    <section
      v-if="searching"
      aria-labelledby="help-results-heading"
      class="space-y-3"
    >
      <h2 id="help-results-heading" class="font-bold text-xl">Réponses</h2>
      <LoadStatus
        :state="results.state.value"
        :skeleton="results.data.value ? undefined : 'lines'"
        loading="Recherche…"
        failed="La recherche n'a pas abouti."
        :retry="results.load"
      />
      <template v-if="results.data.value">
        <ul v-if="results.data.value.length" class="grid lg:grid-cols-2 gap-3">
          <li v-for="article in results.data.value" :key="article.slug">
            <HelpArticleItem :article="article" with-source />
          </li>
        </ul>
        <div v-else class="alert" role="note">
          <i class="ph ph-info" aria-hidden="true"></i>
          <span>
            Aucune réponse à « {{ question }} ». Essayez d'autres mots ; la
            question est transmise aux admins, sans votre nom, pour compléter
            l'aide. La communauté peut aussi vous répondre sur Discord.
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
      <section
        v-if="featured.length"
        aria-labelledby="help-featured-heading"
        class="space-y-3"
      >
        <h2 id="help-featured-heading" class="font-bold text-xl">
          Questions fréquentes
        </h2>
        <ul class="grid lg:grid-cols-2 gap-3">
          <li v-for="article in featured" :key="article.slug">
            <HelpArticleItem :article="article" with-source />
          </li>
        </ul>
      </section>

      <nav v-if="guides.length > 1" aria-label="Guides" class="flex justify-center">
        <!-- As the rules' tabs; inactive at /80: daisyUI's own tint fails contrast on the page's background. -->
        <div class="tabs tabs-box">
          <RouterLink
            v-for="item in guides"
            :key="item.key"
            :to="item.key === 'faq' ? '/aide/' : { path: '/aide/', query: { guide: item.key } }"
            class="tab gap-1"
            :class="guide === item.key ? 'tab-active' : 'text-base-content/80'"
            :aria-current="guide === item.key ? 'page' : undefined"
          >
            <i class="ph" :class="item.icon" aria-hidden="true"></i> {{ item.label }}
          </RouterLink>
        </div>
      </nav>

      <section
        v-for="group in groups"
        :key="group.source"
        :aria-labelledby="`help-${group.source}-heading`"
        class="space-y-4"
      >
        <h2 :id="`help-${group.source}-heading`" class="font-bold text-xl">
          {{ group.label }}
        </h2>
        <div class="md:columns-2 gap-x-8">
          <div
            v-for="category in group.categories"
            :key="category.name"
            class="space-y-2 break-inside-avoid mb-5"
          >
            <h3 class="font-bold">{{ category.name }}</h3>
            <ul class="space-y-1">
              <li v-for="article in category.articles" :key="article.slug">
                <RouterLink
                  :to="`/aide/${article.slug}/`"
                  class="link link-hover"
                  >{{ article.title }}</RouterLink
                >
              </li>
            </ul>
          </div>
        </div>
      </section>

      <p class="text-sm text-base-content/70">
        Les commandes du bot sont expliquées sur la page
        <RouterLink to="/aide/commandes-discord/" class="link"
          >Commandes Discord</RouterLink
        >.
      </p>
    </template>
    <StaleToast :stale="index.stale.value" />
  </div>
</template>
