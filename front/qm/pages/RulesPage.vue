<script setup lang="ts">
/**
 * The club's rules (`/reglement/`, `/reglement/mj/`): public, for a newcomer who cannot log in
 * yet. The version in force, its articles numbered, each with its short version (if it has
 * one) and its full text, which prevails. An article's anchor is its number (`#article-3`,
 * `#article-mj-3`), which the Discord channel's « Détail » links to. The public site shows the
 * same pages (`club-jdr.fr/reglement/`), their canonical address. A logged-in member accepts
 * the rules here (a GM the GMs'). Under an article, its sanctions table, folded.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, watchEffect } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet } from "@shared/api/client";
import { frontConfig } from "@shared/config";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { formatDate } from "@shared/format";

import SanctionsTable from "../components/SanctionsTable.vue";
import { actionError } from "../gameDetails";
import { acceptRules, mustAccept, RULES, rulesDocumentOf } from "../rules";

const route = useRoute();
const document = computed(() => rulesDocumentOf(route));

const page = useResource(
  () => apiGet("/rules/{document}/", { document: document.value }),
  {
    immediate: false,
    key: () => `rules ${document.value}`,
  },
);
watch(document, () => void page.load(), { immediate: true });

// Arriving from Discord on `#article-<n>`: show that article once the page is there.
watch(page.data, async (data) => {
  if (!data || !route.hash) return;
  await nextTick();
  globalThis.document.getElementById(route.hash.slice(1))?.scrollIntoView();
});

// The public site shows the same pages: they are the reference for search engines.
const canonical = globalThis.document.createElement("link");
canonical.rel = "canonical";
watchEffect(() => {
  canonical.href = `${frontConfig().siteUrl}${RULES[document.value].path}`;
});
onMounted(() => globalThis.document.head.append(canonical));
onBeforeUnmount(() => canonical.remove());

// Accepting: the general rules for every member, the GMs' for the GMs.
const { session } = useSession();
const concerned = computed(() => !!session.user && (document.value === "general" || session.user.is_gm));
const toAccept = computed(() => concerned.value && mustAccept(session.user, document.value));
const { busy, run } = useAction();
const acceptError = ref("");
const justAccepted = ref(false);
watch(document, () => {
  acceptError.value = "";
  justAccepted.value = false;
});
function accept(): void {
  void run(
    async () => {
      acceptError.value = "";
      await acceptRules(document.value);
      justAccepted.value = true;
    },
    (failure) => {
      acceptError.value = actionError(failure, "Impossible d'enregistrer votre acceptation. Réessayez.", {
        VIEWING_AS: "On n'accepte pas le règlement au nom d'un·e membre en l'incarnant.",
      });
    },
  );
}


const heading = (article: { emoji: string; label: string; title: string }) =>
  `${article.emoji ? `${article.emoji} ` : ""}${article.label} – ${article.title}`;
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-scroll" aria-hidden="true"></i> {{ RULES[document].name }}
  </h1>
  <nav aria-label="Règlements" class="flex justify-center mb-4">
    <!-- Inactive tab at /80: daisyUI's own tint fails contrast on the page's background. -->
    <div class="tabs tabs-box">
      <RouterLink
        v-for="(rules, key) in RULES"
        :key="key"
        :to="rules.path"
        class="tab"
        :class="key === document ? 'tab-active' : 'text-base-content/80'"
        :aria-current="key === document ? 'page' : undefined"
      >
        {{ rules.tab }}
      </RouterLink>
    </div>
  </nav>
  <LoadStatus
    :state="page.state.value"
    :skeleton="page.data.value ? undefined : 'card'"
    loading="Chargement du règlement…"
    not-found="Ce règlement n'est pas encore publié."
    failed="Impossible de charger le règlement."
    :retry="page.load"
  />

  <template v-if="page.data.value">
    <p class="text-center text-base-content/70 mb-4">
      Version {{ page.data.value.number }}, en vigueur depuis le
      {{ formatDate(page.data.value.published_at, "long") }}. Le texte complet
      de chaque article fait foi.
    </p>
    <div v-if="concerned" class="card bg-base-100 max-w-2xl mx-auto mb-4">
      <div class="card-body p-4 flex-row flex-wrap items-center justify-center gap-3 text-center">
        <template v-if="toAccept">
          <p>Vous n'avez pas encore accepté ce règlement.</p>
          <button type="button" class="btn btn-primary btn-sm" :disabled="busy" @click="accept">
            <i class="ph ph-check" aria-hidden="true"></i> J'accepte ce règlement
          </button>
        </template>
        <p v-else role="status">
          <i class="ph ph-check-circle text-success-accent" aria-hidden="true"></i>
          {{ justAccepted ? "C'est noté : vous acceptez ce règlement." : "Vous avez accepté ce règlement." }}
        </p>
        <p v-if="acceptError" role="alert" class="w-full text-sm text-error-accent">{{ acceptError }}</p>
      </div>
    </div>

    <div class="flex flex-col md:flex-row gap-4 items-start">
      <nav class="w-full md:w-72 shrink-0 md:self-stretch" aria-labelledby="rules-contents">
        <div
          class="card glass-nav bg-base-100 md:sticky md:top-24 md:max-h-[calc(100vh-7rem)] md:overflow-y-auto"
        >
          <h2 id="rules-contents" class="font-bold px-4 pt-4">Sommaire</h2>
          <ul class="menu w-full">
            <li v-for="article in page.data.value.articles" :key="article.id">
              <a :href="`#${article.anchor}`">{{
                heading(article)
              }}</a>
            </li>
          </ul>
        </div>
      </nav>

      <div class="flex-1 min-w-0 space-y-4">
        <section
          v-for="article in page.data.value.articles"
          :id="article.anchor"
          :key="article.id"
          class="card bg-base-100 scroll-mt-24"
          :aria-labelledby="`${article.anchor}-title`"
        >
          <div class="card-body p-4 sm:p-6 gap-3">
            <h2
              :id="`${article.anchor}-title`"
              class="text-xl font-bold"
            >
              {{ heading(article) }}
            </h2>
            <!-- The summary is Discord's: here the full text alone. -->
            <!-- eslint-disable vue/no-v-html -- sanitized by the API (core/web/markdown.py) -->
            <div
              class="prose max-w-none leading-relaxed"
              v-html="article.body_html"
            ></div>
            <!-- eslint-enable vue/no-v-html -->
            <SanctionsTable v-if="article.breaches.length" :breaches="article.breaches" :label="article.label" />
          </div>
        </section>
      </div>
    </div>
  </template>
</template>
