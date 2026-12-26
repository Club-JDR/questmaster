<script setup lang="ts">
/**
 * An article of the help centre (`/aide/<slug>/`): public. Its short answer, its detail, the
 * page where it is done and that page's guided tour if it has one, related articles, and « Cette réponse vous a-t-elle aidé ? » (counted
 * without a name, for the admins).
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import { pageTitle } from "@shared/a11y";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import StaleToast from "../components/StaleToast.vue";
import HelpSearchBox from "../components/help/HelpSearchBox.vue";
import { AUDIENCE_LABELS, GUIDES, guideOf, helpPath, SOURCE_LABELS } from "../help";
import { tourLink } from "../tourPages";

const route = useRoute();
const slug = computed(() => String(route.params.slug));

const page = useResource(() => apiGet("/help/{slug}/", { slug: slug.value }), {
  immediate: false,
  key: () => `help ${slug.value}`,
});

/** The guide it is read in, for the way back (the FAQ's link is the centre's). */
const guide = computed(() => {
  const key = page.data.value ? guideOf(page.data.value.audience) : "faq";
  return key === "faq" ? null : GUIDES.find((g) => g.key === key)!;
});

/** What the reader answered about this article: null until they do. */
const answered = ref<boolean | null>(null);
const failure = ref("");
watch(
  slug,
  () => {
    answered.value = null;
    failure.value = "";
    void page.load();
  },
  { immediate: true },
);
watch(
  page.data,
  (data) => {
    if (data) document.title = pageTitle(data.title);
  },
  { immediate: true },
);

/** The address starting the guided tour of the article's page, if it has one. */
const tour = computed(() => tourLink(page.data.value?.link_path));

const { busy, run } = useAction();

async function answer(helpful: boolean): Promise<void> {
  await run(
    async () => {
      failure.value = "";
      await apiSend(
        "post",
        "/help/{slug}/feedback/",
        { slug: slug.value },
        { helpful },
      );
      answered.value = helpful;
    },
    () => {
      failure.value =
        "Votre réponse n'a pas pu être enregistrée. Réessayez plus tard.";
    },
  );
}
</script>

<template>
  <div class="space-y-4">
    <HelpSearchBox />
    <nav aria-label="Fil d'Ariane" class="breadcrumbs text-sm">
      <ul>
        <li><RouterLink to="/aide/">Centre d'aide</RouterLink></li>
        <li v-if="guide">
          <RouterLink :to="{ path: '/aide/', query: { guide: guide.key } }">{{ guide.label }}</RouterLink>
        </li>
        <li v-if="page.data.value" aria-current="page">
          {{ page.data.value.category }}
        </li>
      </ul>
    </nav>

    <h1 v-if="page.state.value === 'loading'" class="sr-only">Aide</h1>
    <LoadStatus
      :state="page.state.value"
      :skeleton="page.data.value ? undefined : 'card'"
      loading="Chargement de la réponse…"
      not-found="Cette réponse n'existe pas, ou plus."
      failed="Impossible de charger cette réponse."
      page
      :retry="page.load"
    >
      <template v-if="page.state.value === 'not-found'" #actions>
        <RouterLink to="/aide/" class="btn btn-primary">
          <i class="ph-bold ph-lifebuoy" aria-hidden="true"></i> Chercher dans
          l'aide
        </RouterLink>
      </template>
    </LoadStatus>

    <div
      v-if="page.data.value"
      class="flex flex-col lg:flex-row gap-4 items-start"
    >
      <article class="card bg-base-100 w-full lg:flex-1 min-w-0">
        <div class="card-body p-4 sm:p-6 gap-4">
          <header class="space-y-2">
            <h1 class="text-2xl font-black leading-tight">
              {{ page.data.value.title }}
            </h1>
            <p class="flex flex-wrap gap-2 text-sm text-base-content/70">
              <span
                >{{ SOURCE_LABELS[page.data.value.source] }} ·
                {{ page.data.value.category }}</span
              >
              <span
                v-if="page.data.value.audience !== 'all'"
                class="badge badge-outline badge-sm"
              >
                {{ AUDIENCE_LABELS[page.data.value.audience] }}
              </span>
            </p>
          </header>
          <!-- eslint-disable vue/no-v-html -- sanitized by the API (core/web/markdown.py) -->
          <div
            class="prose max-w-none font-semibold"
            v-html="page.data.value.summary_html"
          ></div>
          <div
            v-if="page.data.value.body_html"
            class="prose max-w-none leading-relaxed"
            v-html="page.data.value.body_html"
          ></div>
          <!-- eslint-enable vue/no-v-html -->
          <p v-if="page.data.value.link_path" class="flex flex-wrap gap-2">
            <RouterLink
              :to="page.data.value.link_path"
              class="btn btn-primary btn-sm"
            >
              <i class="ph-bold ph-arrow-right" aria-hidden="true"></i>
              {{ page.data.value.source === "rules" ? "Lire dans le règlement" : "Y aller" }}
            </RouterLink>
            <RouterLink v-if="tour" :to="tour" class="btn btn-sm">
              <i class="ph ph-compass" aria-hidden="true"></i> Visite guidée
            </RouterLink>
          </p>
        </div>
      </article>

      <aside
        class="w-full lg:w-80 shrink-0 space-y-4"
        aria-label="Autour de cette réponse"
      >
        <section
          class="card bg-base-100"
          aria-labelledby="help-feedback-heading"
        >
          <div class="card-body p-4 sm:p-6 gap-3">
            <h2 id="help-feedback-heading" class="font-bold">
              Cette réponse vous a-t-elle aidé ?
            </h2>
            <div v-if="answered === null" class="flex flex-wrap gap-2">
              <button
                type="button"
                class="btn btn-sm"
                :disabled="busy"
                @click="answer(true)"
              >
                <i class="ph ph-thumbs-up" aria-hidden="true"></i> Oui
              </button>
              <button
                type="button"
                class="btn btn-sm"
                :disabled="busy"
                @click="answer(false)"
              >
                <i class="ph ph-thumbs-down" aria-hidden="true"></i> Non
              </button>
            </div>
            <output class="block text-sm">
              <template v-if="answered === true"
                >Merci pour votre réponse !</template
              >
              <template v-else-if="answered === false">
                Merci : les admins en tiennent compte pour améliorer l'aide. Une
                question précise ? Tapez
                <code>/aide</code> sur Discord, ou demandez à la communauté.
              </template>
            </output>
            <div v-if="failure" role="alert" class="alert alert-error text-sm">
              {{ failure }}
            </div>
          </div>
        </section>

        <section
          v-if="page.data.value.related.length"
          class="card bg-base-100"
          aria-labelledby="help-related-heading"
        >
          <div class="card-body p-4 sm:p-6 gap-2">
            <h2 id="help-related-heading" class="font-bold">Voir aussi</h2>
            <ul class="list-disc pl-6 space-y-1">
              <li
                v-for="related in page.data.value.related"
                :key="related.slug"
              >
                <RouterLink :to="helpPath(related.slug)" class="link">{{
                  related.title
                }}</RouterLink>
              </li>
            </ul>
          </div>
        </section>
      </aside>
    </div>
    <StaleToast :stale="page.stale.value" />
  </div>
</template>
