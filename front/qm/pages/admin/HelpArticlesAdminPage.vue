<script setup lang="ts">
/**
 * The help centre's articles (`/admin/aide/`, `help.manage`): the FAQ, written here and put in
 * order (the Discord channel follows it), then the user guide, whose texts come from its files
 * (`qm/help/`), and the published rules' articles: only their search settings change here.
 */
import { computed, ref } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { moved, type HelpArticleAdmin } from "../../admin/help";
import { type ActionStatus, useDeletion } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { AUDIENCE_LABELS } from "../../help";

const articles = useResource(() => apiGet("/help-articles/"));
const faq = computed<HelpArticleAdmin[]>(() => (articles.data.value ?? []).filter((a) => a.source === "faq"));
/** The sources written elsewhere, of which only the search settings change here. */
const READ_ONLY = [
  {
    source: "guide",
    title: "Guide de QuestMaster",
    empty: "Aucun article : le guide est recopié à la mise en production (flask sync-help-guide).",
  },
  {
    source: "rules",
    title: "Règlement",
    empty: "Aucun article : ceux du règlement s'ajoutent à la publication d'une version.",
  },
] as const;
const readOnly = computed(() =>
  READ_ONLY.map((section) => ({
    ...section,
    articles: (articles.data.value ?? []).filter((a) => a.source === section.source),
  })),
);

const deletion = useDeletion(
  (article: HelpArticleAdmin) => apiSend("delete", "/help-articles/{id}/", { id: article.id }),
  articles.refresh,
  { done: "Question supprimée." },
);

const { busy: moving, run } = useAction();
const moveStatus = ref<ActionStatus | null>(null);
const status = computed(() => moveStatus.value ?? deletion.status.value);

async function move(article: HelpArticleAdmin, step: -1 | 1): Promise<void> {
  await run(
    async () => {
      moveStatus.value = null;
      await apiSend("put", "/help-articles/order/", {}, { ids: moved(faq.value, article.id, step) });
      await articles.refresh();
      moveStatus.value = { ok: true, message: `« ${article.title} » déplacée.` };
    },
    () => {
      moveStatus.value = { ok: false, message: "Le déplacement a échoué. Rechargez la page." };
    },
  );
}

const feedback = (article: HelpArticleAdmin) => `${article.helpful} oui, ${article.unhelpful} non`;
</script>

<template>
  <AdminPageHeader title="Aide" icon="ph-lifebuoy">
    <RouterLink to="/admin/aide/recherche/" class="btn btn-sm gap-1">
      <i class="ph ph-magnifying-glass" aria-hidden="true"></i> Recherche
    </RouterLink>
    <RouterLink to="/aide/" class="btn btn-sm gap-1">
      <i class="ph ph-eye" aria-hidden="true"></i> Voir l'aide
    </RouterLink>
    <RouterLink to="/admin/aide/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle question
    </RouterLink>
  </AdminPageHeader>
  <p class="mb-3">
    La FAQ est écrite ici ; ses questions publiées et cochées « Discord » sont tenues à jour par le bot dans le salon de
    la FAQ, dans cet ordre. Le guide de QuestMaster est écrit dans le code et recopié à chaque mise en production, les
    articles du règlement suivent sa dernière version publiée : ici, seuls leurs réglages de recherche changent.
  </p>
  <AdminActionStatus :status="status" />
  <LoadStatus
    :state="articles.state.value"
    :retry="articles.load"
    :skeleton="articles.data.value ? undefined : 'table'"
    loading="Chargement de l'aide…"
    failed="Impossible de charger l'aide."
  />
  <template v-if="articles.data.value">
    <section aria-labelledby="faq-heading" class="mb-6">
      <h2 id="faq-heading" class="font-bold text-lg mb-2">FAQ du Club</h2>
      <div class="card bg-base-100 overflow-x-auto">
        <table class="table table-zebra">
          <thead>
            <tr>
              <th scope="col">Ordre</th>
              <th scope="col">Question</th>
              <th scope="col">Catégorie</th>
              <th scope="col">État</th>
              <th scope="col">Avis</th>
              <th scope="col" class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(article, index) in faq" :key="article.id">
              <td class="whitespace-nowrap">
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :disabled="moving || index === 0"
                  :aria-label="`Monter ${article.title}`"
                  :title="`Monter ${article.title}`"
                  @click="move(article, -1)"
                >
                  <i class="ph ph-arrow-up" aria-hidden="true"></i>
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-xs"
                  :disabled="moving || index === faq.length - 1"
                  :aria-label="`Descendre ${article.title}`"
                  :title="`Descendre ${article.title}`"
                  @click="move(article, 1)"
                >
                  <i class="ph ph-arrow-down" aria-hidden="true"></i>
                </button>
              </td>
              <td>
                <strong>{{ article.title }}</strong>
                <span v-if="article.audience !== 'all'" class="badge badge-outline badge-sm ml-1">
                  {{ AUDIENCE_LABELS[article.audience] }}
                </span>
                <span v-if="article.featured" class="block text-sm text-base-content/70">Mise en avant</span>
              </td>
              <td>{{ article.category }}</td>
              <td>
                {{ article.published ? "Publiée" : "Brouillon" }}
                <span v-if="article.published && article.discord" class="block text-sm text-base-content/70">
                  Sur Discord
                </span>
              </td>
              <td class="whitespace-nowrap text-sm">{{ feedback(article) }}</td>
              <td class="text-right whitespace-nowrap">
                <RouterLink
                  :to="`/admin/aide/${article.id}/edit`"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Éditer ${article.title}`"
                  :title="`Éditer ${article.title}`"
                >
                  <i class="ph ph-pencil-simple" aria-hidden="true"></i>
                </RouterLink>
                <DeleteButton :name="article.title" :busy="deletion.busy.value" @confirm="deletion.run(article)" />
              </td>
            </tr>
            <tr v-if="!faq.length">
              <td colspan="6" class="text-center text-base-content/70 py-6">Aucune question.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section
      v-for="section in readOnly"
      :key="section.source"
      :aria-labelledby="`${section.source}-heading`"
    >
      <h2 :id="`${section.source}-heading`" class="font-bold text-lg mb-2">{{ section.title }}</h2>
      <div class="card bg-base-100 overflow-x-auto">
        <table class="table table-zebra">
          <thead>
            <tr>
              <th scope="col">Article</th>
              <th scope="col">Catégorie</th>
              <th scope="col">Avis</th>
              <th scope="col" class="text-right">Réglages</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="article in section.articles" :key="article.id">
              <td>
                <strong>{{ article.title }}</strong>
                <span v-if="article.featured" class="block text-sm text-base-content/70">Mis en avant</span>
              </td>
              <td>{{ article.category }}</td>
              <td class="whitespace-nowrap text-sm">{{ feedback(article) }}</td>
              <td class="text-right">
                <RouterLink
                  :to="`/admin/aide/${article.id}/edit`"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Réglages de recherche de ${article.title}`"
                  :title="`Réglages de recherche de ${article.title}`"
                >
                  <i class="ph ph-sliders-horizontal" aria-hidden="true"></i>
                </RouterLink>
              </td>
            </tr>
            <tr v-if="!section.articles.length">
              <td colspan="4" class="text-center text-base-content/70 py-6">{{ section.empty }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
