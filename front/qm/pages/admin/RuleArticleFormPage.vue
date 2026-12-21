<script setup lang="ts">
/**
 * Write or change an article of the rules' draft (`/admin/reglement/new`,
 * `/admin/reglement/<id>/edit`, and the same under `/admin/reglement/mj/`, `rules.manage`).
 * Seen on the public page and on Discord once the document is published.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend, ApiError } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { RULE_LIMITS, RULES, rulesDocumentOf, type RuleArticle } from "../../rules";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-sm text-base-content/70";

const route = useRoute();
const document = rulesDocumentOf(route);
const LIST = RULES[document].admin;

function toForm(article: RuleArticle | null) {
  return {
    emoji: article?.emoji ?? "",
    title: article?.title ?? "",
    summary: article?.summary ?? "",
    body: article?.body_md ?? "",
  };
}
type Form = ReturnType<typeof toForm>;

const body = (values: Form) => ({
  emoji: values.emoji.trim(),
  title: values.title.trim(),
  summary: values.summary.trim(),
  body_md: values.body.trim(),
});

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (articleId) => apiGet("/rule-articles/{id}/", { id: articleId }),
  toForm,
  save: (articleId, values: Form) =>
    articleId === null
      ? apiSend("post", "/rule-documents/{document}/articles/", { document }, body(values))
      : apiSend("patch", "/rule-articles/{id}/", { id: articleId }, body(values)),
  list: LIST,
  messages: {
    created: "Article ajouté au brouillon. Publiez pour le montrer.",
    updated: "Article mis à jour dans le brouillon. Publiez pour le montrer.",
  },
  errors: {
    emoji: `L'émoji tient en ${RULE_LIMITS.emoji} caractères au maximum.`,
    title: `Il faut un titre, de ${RULE_LIMITS.title} caractères au maximum.`,
    summary: `La version courte tient en ${RULE_LIMITS.summary} caractères au maximum.`,
    body_md: `Il faut le texte complet, de ${RULE_LIMITS.body} caractères au maximum.`,
  },
  worded: (failure) =>
    failure instanceof ApiError && failure.code === "RULES_FULL"
      ? `Ce règlement a déjà ${RULE_LIMITS.articles} articles, le maximum.`
      : null,
});

const title = computed(() => (id.value === null ? "Nouvel article" : "Article du règlement"));
</script>

<template>
  <AdminPageHeader :title="title" icon="ph-scroll" />
  <p class="mb-3 text-base-content/70">{{ RULES[document].name }}</p>
  <LoadStatus
    :state="row.state.value"
    :retry="row.load"
    not-found="Article introuvable."
    failed="Impossible de charger l'article."
  >
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'input', 'textarea', 'textarea']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-2xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div class="grid grid-cols-[6rem_1fr] gap-3">
        <div class="flex flex-col gap-1">
          <label for="emoji" :class="LABEL">Émoji</label>
          <input id="emoji" v-model="form.emoji" type="text" class="input w-full" :maxlength="RULE_LIMITS.emoji" autocomplete="off" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="title" :class="LABEL">Titre</label>
          <input id="title" v-model="form.title" type="text" class="input w-full" required :maxlength="RULE_LIMITS.title" autocomplete="off" aria-describedby="title-hint" />
          <p id="title-hint" :class="HINT">Sans son numéro, qui suit l'ordre des articles.</p>
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <label for="summary" :class="LABEL">Version courte, pour le salon Discord (facultatif)</label>
        <textarea id="summary" v-model="form.summary" rows="4" class="textarea w-full" :maxlength="RULE_LIMITS.summary" aria-describedby="summary-hint"></textarea>
        <p id="summary-hint" :class="HINT">
          Vide : le texte complet s'affiche dans le salon, sans bouton « Détail ». Markdown ;
          {{ form.summary.length }} caractères sur {{ RULE_LIMITS.summary }}.
        </p>
      </div>
      <div class="flex flex-col gap-1">
        <label for="body" :class="LABEL">Texte complet</label>
        <textarea id="body" v-model="form.body" rows="12" class="textarea w-full font-mono text-sm" required :maxlength="RULE_LIMITS.body" aria-describedby="body-hint"></textarea>
        <p id="body-hint" :class="HINT">
          Il fait foi. Markdown ; un salon s'écrit <code>&lt;#identifiant|Nom affiché&gt;</code>, une commande <code>`/signaler`</code>.
          {{ form.body.length }} caractères sur {{ RULE_LIMITS.body }}.
        </p>
      </div>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
