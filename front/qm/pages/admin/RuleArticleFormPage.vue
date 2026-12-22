<script setup lang="ts">
/**
 * Write or change an article of the rules' draft (`/admin/reglement/new`,
 * `/admin/reglement/<id>/edit`, and the same under `/admin/reglement/mj/`, `rules.manage`).
 * Seen on the public page and on Discord once the document is published, its sanctions table with
 * it: each breach of the article and its sanctions, the first time to the fourth.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend, ApiError } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";

import { useAdminForm } from "../../admin/forms";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { RULE_ARTICLE_TOUR } from "../../tours";
import { timeName } from "@shared/sanctions";

import {
  BREACH_LIMITS,
  RULE_LIMITS,
  RULES,
  rulesDocumentOf,
  SANCTION_LEVELS,
  type RuleArticle,
  type RuleBreach,
  type SanctionLevel,
} from "../../rules";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-sm text-base-content/70";

const route = useRoute();
const document = rulesDocumentOf(route);
const LIST = RULES[document].admin;

/** A breach as the form edits it: its four sanctions, a blank level for none. */
interface BreachForm {
  id: string | null;
  label: string;
  steps: { level: SanctionLevel | ""; detail: string }[];
}

function toBreachForm(breach: RuleBreach | null): BreachForm {
  return {
    id: breach?.id ?? null,
    label: breach?.label ?? "",
    steps: Array.from({ length: BREACH_LIMITS.steps }, (_, index) => {
      const step = breach?.steps[index];
      return { level: step?.level ?? "", detail: step?.detail ?? "" };
    }),
  };
}

function toForm(article: RuleArticle | null) {
  return {
    emoji: article?.emoji ?? "",
    title: article?.title ?? "",
    summary: article?.summary ?? "",
    body: article?.body_md ?? "",
    breaches: (article?.breaches ?? []).map(toBreachForm),
  };
}
type Form = ReturnType<typeof toForm>;

const body = (values: Form) => ({
  emoji: values.emoji.trim(),
  title: values.title.trim(),
  summary: values.summary.trim(),
  body_md: values.body.trim(),
  // A blank sanction is none: the others close up.
  breaches: values.breaches.map((breach) => ({
    id: breach.id,
    label: breach.label.trim(),
    steps: breach.steps
      .filter((step) => step.level !== "")
      .map((step) => ({ level: step.level as SanctionLevel, detail: step.detail.trim() })),
  })),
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
    breaches:
      `Chaque manquement a un nom (${BREACH_LIMITS.label} caractères au maximum) et au moins une ` +
      `sanction ; une précision tient en ${BREACH_LIMITS.detail} caractères.`,
  },
  worded: (failure) =>
    failure instanceof ApiError && failure.code === "RULES_FULL"
      ? `Ce règlement a déjà ${RULE_LIMITS.articles} articles, le maximum.`
      : null,
});

const title = computed(() => (id.value === null ? "Nouvel article" : "Article du règlement"));

function addBreach(): void {
  form.value.breaches.push(toBreachForm(null));
}
function removeBreach(index: number): void {
  form.value.breaches.splice(index, 1);
}
</script>

<template>
  <PageTour :steps="RULE_ARTICLE_TOUR" :ready="row.state.value === 'ready'" />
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
      <div data-tour="rule-title" class="grid grid-cols-[6rem_1fr] gap-3">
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
      <div data-tour="rule-summary" class="flex flex-col gap-1">
        <label for="summary" :class="LABEL">Version courte, pour le salon Discord (facultatif)</label>
        <textarea id="summary" v-model="form.summary" rows="4" class="textarea w-full" :maxlength="RULE_LIMITS.summary" aria-describedby="summary-hint"></textarea>
        <p id="summary-hint" :class="HINT">
          Vide : le texte complet s'affiche dans le salon, sans bouton « Détail ». Markdown ;
          {{ form.summary.length }} caractères sur {{ RULE_LIMITS.summary }}.
        </p>
      </div>
      <div data-tour="rule-body" class="flex flex-col gap-1">
        <label for="body" :class="LABEL">Texte complet</label>
        <textarea id="body" v-model="form.body" rows="12" class="textarea w-full font-mono text-sm" required :maxlength="RULE_LIMITS.body" aria-describedby="body-hint"></textarea>
        <p id="body-hint" :class="HINT">
          Il fait foi. Markdown ; un salon s'écrit <code>&lt;#identifiant|Nom affiché&gt;</code>, une commande <code>`/signaler`</code>.
          {{ form.body.length }} caractères sur {{ RULE_LIMITS.body }}.
        </p>
      </div>
      <fieldset data-tour="rule-breaches" class="flex flex-col gap-3">
        <legend :class="LABEL">Tableau des sanctions (facultatif)</legend>
        <p id="breaches-hint" :class="HINT">
          Chaque façon d'enfreindre l'article, et sa sanction la première fois, la deuxième… Une
          précision suit la sanction (« + avertissement »). Montré sous l'article, et proposé à la
          modération avec la sanction qui revient au membre.
        </p>
        <div
          v-for="(breach, index) in form.breaches"
          :key="index"
          class="rounded-box border border-base-content/15 p-3 flex flex-col gap-2"
        >
          <div class="flex items-end gap-2">
            <div class="flex flex-col gap-1 flex-1">
              <label :for="`breach-${index}`" :class="LABEL">Manquement {{ index + 1 }}</label>
              <input :id="`breach-${index}`" v-model="breach.label" type="text" class="input w-full" required :maxlength="BREACH_LIMITS.label" autocomplete="off" />
            </div>
            <button type="button" class="btn btn-ghost btn-square" :aria-label="`Retirer le manquement ${index + 1}`" @click="removeBreach(index)">
              <i class="ph ph-trash" aria-hidden="true"></i>
            </button>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <fieldset v-for="(step, time) in breach.steps" :key="time" class="flex flex-col gap-1">
              <legend class="text-sm text-base-content/70">{{ timeName(time + 1) }}</legend>
              <select v-model="step.level" class="select select-sm w-full" :aria-label="`Manquement ${index + 1}, sanction la ${timeName(time + 1)}`">
                <option value="">Aucune</option>
                <option v-for="(name, level) in SANCTION_LEVELS" :key="level" :value="level">{{ name }}</option>
              </select>
              <input
                v-if="step.level"
                v-model="step.detail"
                type="text"
                class="input input-sm w-full"
                :maxlength="BREACH_LIMITS.detail"
                autocomplete="off"
                placeholder="Précision (facultatif)"
                :aria-label="`Manquement ${index + 1}, précision de la sanction la ${timeName(time + 1)}`"
              />
            </fieldset>
          </div>
        </div>
        <button
          type="button"
          class="btn btn-sm self-start"
          :disabled="form.breaches.length >= BREACH_LIMITS.breaches"
          aria-describedby="breaches-hint"
          @click="addBreach"
        >
          <i class="ph ph-plus" aria-hidden="true"></i> Ajouter un manquement
        </button>
      </fieldset>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
