<script setup lang="ts">
/**
 * The rules' articles (`/admin/reglement/`, `/admin/reglement/mj/`, `rules.manage`): the draft,
 * put in order, then published as the next version, which the public page and the Discord
 * rules channel show. Nothing reaches them before « Publier ».
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { apiGet, apiSend, ApiError } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { formatDate } from "@shared/format";

import { moved } from "../../admin/help";
import { type ActionStatus, useDeletion } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { RULES_TOUR } from "../../tours";
import { RULE_LIMITS, RULES, rulesDocumentOf, type RuleArticle } from "../../rules";

const route = useRoute();
const document = computed(() => rulesDocumentOf(route));
const documents = Object.entries(RULES).map(([key, rules]) => ({
  key: key as keyof typeof RULES,
  label: rules.name,
  to: rules.admin,
}));
const draft = useResource(() => apiGet("/rule-documents/{document}/", { document: document.value }), {
  immediate: false,
  key: () => `rules draft ${document.value}`,
});
const articles = computed<RuleArticle[]>(() => draft.data.value?.articles ?? []);
const prefix = computed(() => (document.value === "gm" ? "Article MJ" : "Article "));

const deletion = useDeletion(
  (article: RuleArticle) => apiSend("delete", "/rule-articles/{id}/", { id: article.id }),
  draft.refresh,
  { done: "Article retiré du brouillon." },
);

const { busy, run } = useAction();
const actionStatus = ref<ActionStatus | null>(null);
const status = computed(() => actionStatus.value ?? deletion.status.value);
// The two documents' tabs are one page: switching reloads the draft and clears what the other one said.
watch(
  document,
  () => {
    actionStatus.value = null;
    void draft.load();
  },
  { immediate: true },
);

async function move(article: RuleArticle, step: -1 | 1): Promise<void> {
  await run(
    async () => {
      actionStatus.value = null;
      const ids = moved(articles.value, article.id, step);
      await apiSend("put", "/rule-documents/{document}/order/", { document: document.value }, { ids });
      await draft.refresh();
      actionStatus.value = { ok: true, message: `« ${article.title} » déplacé.` };
    },
    () => {
      actionStatus.value = { ok: false, message: "Le déplacement a échoué. Rechargez la page." };
    },
  );
}

const confirming = ref(false);
/** Whether the members accept the new version again (the first one always asks). */
const askAgain = ref(false);
watch(confirming, (open) => {
  if (open) askAgain.value = false;
});
const firstVersion = computed(() => !draft.data.value?.version);

const PUBLISH_ERRORS: Record<string, string> = {
  RULES_EMPTY: "Le règlement n'a aucun article à publier.",
  RULES_UNCHANGED: "Rien n'a changé depuis la version en vigueur.",
};

async function publish(): Promise<void> {
  confirming.value = false;
  await run(
    async () => {
      actionStatus.value = null;
      const done = await apiSend(
        "post",
        "/rule-documents/{document}/publish/",
        { document: document.value },
        { ask_acceptance: askAgain.value },
      );
      await draft.refresh();
      actionStatus.value = {
        ok: true,
        message: `Version ${done.version?.number} publiée : la page publique la montre, le salon Discord suit.`,
      };
    },
    (failure) => {
      const code = failure instanceof ApiError ? failure.code : null;
      actionStatus.value = {
        ok: false,
        message: (code && PUBLISH_ERRORS[code]) || "La publication a échoué. Réessayez.",
      };
    },
  );
}
</script>

<template>
  <PageTour :steps="RULES_TOUR" :ready="!!draft.data.value" />
  <AdminPageHeader title="Règlement" icon="ph-book-open-text">
    <RouterLink :to="RULES[document].path" data-tour="rules-public" class="btn btn-sm gap-1">
      <i class="ph ph-eye" aria-hidden="true"></i> Voir la page publique
    </RouterLink>
    <RouterLink
      v-if="articles.length < RULE_LIMITS.articles"
      :to="`${RULES[document].admin}new`"
      data-tour="rules-new"
      class="btn btn-primary btn-sm gap-1"
    >
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvel article
    </RouterLink>
  </AdminPageHeader>

  <ViewSwitch data-tour="rules-documents" :model-value="document" label="Règlements" :items="documents" class="mb-4" />

  <p class="mb-3">
    Les articles s'écrivent ici en brouillon : la page publique et le salon Discord du règlement ne changent qu'à
    « Publier », qui crée une nouvelle version. Dans le salon, chaque article montre sa version courte (ou son texte
    complet s'il n'en a pas) ; le bouton « Détail » affiche le texte complet à qui clique.
  </p>
  <AdminActionStatus :status="status" />
  <LoadStatus
    :state="draft.state.value"
    :retry="draft.load"
    :skeleton="draft.data.value ? undefined : 'table'"
    loading="Chargement du règlement…"
    failed="Impossible de charger le règlement."
  />
  <template v-if="draft.data.value">
    <section data-tour="rules-publish" class="card bg-base-100 mb-4" aria-labelledby="rules-publish-heading">
      <div class="card-body p-4 flex-row flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="rules-publish-heading" class="font-bold">
            <template v-if="draft.data.value.version">
              Version {{ draft.data.value.version.number }} en vigueur depuis le
              {{ formatDate(draft.data.value.version.published_at, "long") }}
            </template>
            <template v-else>Jamais publié</template>
          </h2>
          <p class="text-sm text-base-content/70">
            <template v-if="draft.data.value.changes">
              {{ draft.data.value.changes }} article{{ draft.data.value.changes > 1 ? "s" : "" }} à publier
            </template>
            <template v-else>Rien à publier</template>
          </p>
        </div>
        <button
          type="button"
          class="btn btn-primary btn-sm"
          :disabled="busy || !draft.data.value.changes || !articles.length"
          @click="confirming = true"
        >
          <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i> Publier
        </button>
      </div>
    </section>

    <div data-tour="rules-articles" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Ordre</th>
            <th scope="col">Article</th>
            <th scope="col">Dans le salon</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(article, index) in articles" :key="article.id">
            <td class="whitespace-nowrap">
              <button
                type="button"
                class="btn btn-ghost btn-xs"
                :disabled="busy || index === 0"
                :aria-label="`Monter ${article.title}`"
                :title="`Monter ${article.title}`"
                @click="move(article, -1)"
              >
                <i class="ph ph-arrow-up" aria-hidden="true"></i>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs"
                :disabled="busy || index === articles.length - 1"
                :aria-label="`Descendre ${article.title}`"
                :title="`Descendre ${article.title}`"
                @click="move(article, 1)"
              >
                <i class="ph ph-arrow-down" aria-hidden="true"></i>
              </button>
            </td>
            <td>
              <span class="text-sm text-base-content/70">{{ prefix }}{{ index + 1 }}</span>
              <strong class="block">{{ article.emoji }} {{ article.title }}</strong>
            </td>
            <td class="text-sm">{{ article.summary ? "Version courte, avec « Détail »" : "Texte complet" }}</td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`${RULES[document].admin}${article.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${article.title}`"
                :title="`Éditer ${article.title}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton
                :name="article.title"
                question="Retirer cet article du brouillon ? Il reste dans les versions déjà publiées."
                :busy="deletion.busy.value"
                @confirm="deletion.run(article)"
              />
            </td>
          </tr>
          <tr v-if="!articles.length">
            <td colspan="4"><EmptyState text="Aucun article." /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>

  <ModalDialog v-model:open="confirming" :title="`${RULES[document].name} : publier une nouvelle version`" icon="ph-paper-plane-tilt">
    <p class="py-4 text-left whitespace-normal">
      La page publique montre aussitôt la nouvelle version, et le salon Discord du règlement est mis à jour dans la
      minute.
    </p>
    <p v-if="firstVersion" class="text-sm text-left">
      Première version : chacun·e l'accepte avant sa prochaine
      {{ document === "gm" ? "annonce publiée" : "inscription à une partie" }} (sauf les membres déjà là à l'arrivée du
      règlement dans QuestMaster).
    </p>
    <label v-else class="label cursor-pointer justify-start gap-3 whitespace-normal text-left">
      <input v-model="askAgain" type="checkbox" class="checkbox checkbox-sm" />
      <span>
        Demander une nouvelle acceptation
        <span class="block text-xs text-base-content/70">
          Pour un vrai changement de règle : chacun·e accepte de nouveau avant sa prochaine
          {{ document === "gm" ? "annonce publiée" : "inscription" }}. Inutile pour une correction de forme.
        </span>
      </span>
    </label>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="confirming = false">Annuler</button>
      <button type="button" class="btn btn-primary" @click="publish">Publier</button>
    </div>
  </ModalDialog>
</template>
