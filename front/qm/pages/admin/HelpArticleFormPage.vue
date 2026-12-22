<script setup lang="ts">
/**
 * Write or change an article of the help centre (`/admin/aide/new`, `/admin/aide/<id>/edit`,
 * `help.manage`). An FAQ article takes every field; a guide article (from its file) or a rules
 * article (from the published rules) shows its text and takes only its search settings: other
 * wordings and « mis en avant ».
 */
import { computed } from "vue";

import { apiGet, apiSend, ApiError } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonForm from "@shared/components/SkeletonForm.vue";
import { useResource } from "@shared/composables/useResource";

import { useAdminForm } from "../../admin/forms";
import { HELP_LIMITS, lines, type HelpArticleAdmin } from "../../admin/help";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { HELP_ARTICLE_TOUR } from "../../tours";
import { AUDIENCE_LABELS } from "../../help";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const HINT = "text-sm text-base-content/70";
const LIST = "/admin/aide/";

function toForm(article: HelpArticleAdmin | null) {
  return {
    source: article?.source ?? "faq",
    slug: article?.slug ?? "",
    title: article?.title ?? "",
    summary: article?.summary ?? "",
    body: article?.body_md ?? "",
    category: article?.category ?? "",
    audience: article?.audience ?? ("all" as HelpArticleAdmin["audience"]),
    link: article?.link_path ?? "",
    related: article?.related ?? [],
    wordings: article?.wordings.join("\n") ?? "",
    extraWordings: article?.extra_wordings.join("\n") ?? "",
    featured: article?.featured ?? false,
    published: article?.published ?? false,
    discord: article?.discord ?? true,
  };
}
type Form = ReturnType<typeof toForm>;

function body(values: Form) {
  const search = { extra_wordings: lines(values.extraWordings), featured: values.featured };
  if (values.source !== "faq") return search;
  return {
    ...search,
    slug: values.slug.trim() || null,
    title: values.title.trim(),
    summary: values.summary.trim(),
    body_md: values.body.trim(),
    category: values.category.trim(),
    audience: values.audience,
    link_path: values.link.trim() || null,
    related: values.related,
    wordings: lines(values.wordings),
    published: values.published,
    discord: values.discord,
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  load: (articleId) => apiGet("/help-articles/{id}/", { id: articleId }),
  toForm,
  save: (articleId, values: Form) =>
    articleId === null
      ? apiSend("post", "/help-articles/", {}, body(values))
      : apiSend("patch", "/help-articles/{id}/", { id: articleId }, body(values)),
  list: LIST,
  messages: { created: "Question ajoutée à la FAQ.", updated: "Article mis à jour." },
  errors: {
    title: `Il faut une question, de ${HELP_LIMITS.title} caractères au maximum.`,
    summary: `Il faut une réponse courte, de ${HELP_LIMITS.summary} caractères au maximum.`,
    body_md: `Le détail tient en ${HELP_LIMITS.body} caractères au maximum.`,
    category: `Il faut une catégorie, de ${HELP_LIMITS.category} caractères au maximum.`,
    link_path: "Le lien doit être une page de QuestMaster, qui commence par / (ex. /annonces/).",
    related: `${HELP_LIMITS.related} articles liés au maximum.`,
    wordings: `${HELP_LIMITS.wordings} formulations au maximum, de ${HELP_LIMITS.wording} caractères chacune.`,
    extra_wordings: `${HELP_LIMITS.wordings} formulations au maximum, de ${HELP_LIMITS.wording} caractères chacune.`,
  },
  worded: (failure) =>
    failure instanceof ApiError && failure.code === "SLUG_TAKEN"
      ? "Cette adresse est déjà prise par un autre article : changez-la, ou la question."
      : null,
});

// Written elsewhere: the guide in its files, the rules on their own page.
const guide = computed(() => form.value.source !== "faq");
const TITLES = { faq: "Question de la FAQ", guide: "Article du guide", rules: "Article du règlement" } as const;

// The other articles, to link; the categories already used, to propose.
const others = useResource(() => apiGet("/help-articles/"));
const linkable = computed(() =>
  (others.data.value ?? []).filter((article) => article.id !== id.value && article.published),
);
const categories = computed(() => [
  ...new Set((others.data.value ?? []).filter((a) => a.source === "faq").map((a) => a.category)),
]);
</script>

<template>
  <PageTour :steps="HELP_ARTICLE_TOUR" :ready="row.state.value === 'ready'" />
  <AdminPageHeader
    :title="id === null ? 'Nouvelle question' : TITLES[form.source]"
    icon="ph-lifebuoy"
  />
  <LoadStatus
    :state="row.state.value"
    :retry="row.load"
    not-found="Article introuvable."
    failed="Impossible de charger l'article."
  >
    <template v-if="!row.data.value" #skeleton>
      <SkeletonForm :fields="['input', 'textarea', 'textarea', 'input', 'input', 'textarea']" />
    </template>
  </LoadStatus>
  <div v-if="row.state.value === 'ready'" class="card bg-base-100 max-w-2xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <template v-if="guide">
        <div data-tour="help-article-source" class="alert" role="note">
          <i class="ph ph-info" aria-hidden="true"></i>
          <span v-if="form.source === 'rules'">
            Son texte vient de la dernière version publiée du règlement : il se change dans
            <RouterLink to="/admin/reglement/" class="link">l'administration du règlement</RouterLink>.
          </span>
          <span v-else>
            Son texte vient du fichier <code>qm/help/{{ form.slug }}.md</code>, recopié à chaque mise en production :
            il se change dans le code.
          </span>
        </div>
        <div>
          <h2 class="font-bold text-lg">{{ form.title }}</h2>
          <p :class="HINT">{{ form.category }} · {{ AUDIENCE_LABELS[form.audience] }}</p>
          <p class="mt-2 whitespace-pre-line">{{ form.summary }}</p>
          <p v-if="form.wordings" :class="[HINT, 'mt-2']">Formulations du fichier : {{ lines(form.wordings).join(", ") }}</p>
        </div>
      </template>

      <template v-else>
        <div data-tour="help-article-question" class="flex flex-col gap-1">
          <label for="title" :class="LABEL">Question</label>
          <input id="title" v-model="form.title" type="text" class="input w-full" required :maxlength="HELP_LIMITS.title" autocomplete="off" />
        </div>
        <div data-tour="help-article-answer" class="flex flex-col gap-1">
          <label for="summary" :class="LABEL">Réponse courte</label>
          <textarea id="summary" v-model="form.summary" rows="3" class="textarea w-full" required :maxlength="HELP_LIMITS.summary" aria-describedby="summary-hint"></textarea>
          <p id="summary-hint" :class="HINT">
            Affichée sous la question dans le salon Discord et dans les résultats. Markdown ;
            {{ form.summary.length }} caractères sur {{ HELP_LIMITS.summary }}.
          </p>
        </div>
        <div class="flex flex-col gap-1">
          <label for="body" :class="LABEL">Détail (facultatif)</label>
          <textarea id="body" v-model="form.body" rows="10" class="textarea w-full font-mono text-sm" :maxlength="HELP_LIMITS.body" aria-describedby="body-hint"></textarea>
          <p id="body-hint" :class="HINT">
            Sur Discord, derrière le bouton « Réponse ». Markdown ; un salon s'écrit <code>&lt;#identifiant|Nom affiché&gt;</code>, une commande <code>`/signaler`</code>.
            {{ form.body.length }} caractères sur {{ HELP_LIMITS.body }}.
          </p>
        </div>
        <div data-tour="help-article-audience" class="grid sm:grid-cols-2 gap-3">
          <div class="flex flex-col gap-1">
            <label for="category" :class="LABEL">Catégorie</label>
            <input id="category" v-model="form.category" type="text" class="input w-full" required list="help-categories" :maxlength="HELP_LIMITS.category" autocomplete="off" />
            <datalist id="help-categories">
              <option v-for="category in categories" :key="category" :value="category"></option>
            </datalist>
          </div>
          <div class="flex flex-col gap-1">
            <label for="audience" :class="LABEL">Surtout pour</label>
            <select id="audience" v-model="form.audience" class="select w-full">
              <option v-for="(label, value) in AUDIENCE_LABELS" :key="value" :value="value">{{ label }}</option>
            </select>
          </div>
        </div>
        <div data-tour="help-article-link" class="flex flex-col gap-1">
          <label for="link" :class="LABEL">Page où le faire (facultatif)</label>
          <input id="link" v-model="form.link" type="text" class="input w-full" :maxlength="HELP_LIMITS.link" placeholder="/annonces/" autocomplete="off" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="slug" :class="LABEL">Adresse (facultatif)</label>
          <input id="slug" v-model="form.slug" type="text" class="input w-full" :maxlength="HELP_LIMITS.slug" autocomplete="off" aria-describedby="slug-hint" />
          <p id="slug-hint" :class="HINT">/aide/…/ ; vide, elle est tirée de la question.</p>
        </div>
        <fieldset v-if="linkable.length">
          <legend :class="LABEL">Articles liés ({{ HELP_LIMITS.related }} au maximum)</legend>
          <div class="max-h-48 overflow-y-auto rounded-box border border-base-300 p-2">
            <label v-for="article in linkable" :key="article.id" class="flex items-start gap-2 py-1 cursor-pointer">
              <input
                v-model="form.related"
                type="checkbox"
                class="checkbox checkbox-sm mt-0.5"
                :value="article.slug"
                :disabled="!form.related.includes(article.slug) && form.related.length >= HELP_LIMITS.related"
              />
              <span>{{ article.title }}</span>
            </label>
          </div>
        </fieldset>
        <div data-tour="help-article-wordings" class="flex flex-col gap-1">
          <label for="wordings" :class="LABEL">Autres formulations, une par ligne</label>
          <textarea id="wordings" v-model="form.wordings" rows="3" class="textarea w-full" aria-describedby="wordings-hint"></textarea>
          <p id="wordings-hint" :class="HINT">
            Les mots que les membres emploient : « lapin », « no-show », « joueur pas venu ». Ils comptent autant que la
            question dans la recherche.
          </p>
        </div>
        <label data-tour="help-article-publish" class="flex items-center gap-2 cursor-pointer">
          <input v-model="form.published" type="checkbox" class="checkbox checkbox-sm" />
          {{ form.audience === "admin" ? "Publiée (lue par les admins seulement)" : "Publiée (lue par tout le monde)" }}
        </label>
        <label v-if="form.audience !== 'admin'" class="flex items-center gap-2 cursor-pointer">
          <input v-model="form.discord" type="checkbox" class="checkbox checkbox-sm" /> Dans le salon Discord de la FAQ
        </label>
        <p v-else :class="HINT">Le guide des admins n'est jamais dans le salon Discord de la FAQ.</p>
      </template>

      <div data-tour="help-article-extra" class="flex flex-col gap-1">
        <label for="extra-wordings" :class="LABEL">
          {{ guide ? "Autres formulations, une par ligne" : "Formulations ajoutées pour la recherche, une par ligne" }}
        </label>
        <textarea id="extra-wordings" v-model="form.extraWordings" rows="3" class="textarea w-full" aria-describedby="extra-hint"></textarea>
        <p id="extra-hint" :class="HINT">
          Gardées à part : une mise en production ne les remplace jamais. Les recherches sans réponse en donnent des idées.
        </p>
      </div>
      <label class="flex items-center gap-2 cursor-pointer">
        <input v-model="form.featured" type="checkbox" class="checkbox checkbox-sm" /> Mise en avant quand rien n'est tapé
      </label>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>
