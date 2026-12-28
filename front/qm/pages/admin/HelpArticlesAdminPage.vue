<script setup lang="ts">
/**
 * The help centre's articles (`/admin/aide/`, `help.manage`), one tab per source (`?source=`): the
 * FAQ, written here and put in order (the Discord channel follows it), the user guide, whose texts
 * come from its files (`qm/help/`), and the published rules' articles, copied so that the search
 * finds them: only the search settings of these two change here. FAQ articles ticked are published,
 * unpublished, put forward or not, at once (`POST /help-articles/bulk/`).
 */
import { computed, ref } from "vue";
import { useRoute } from "vue-router";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { moved, type HelpArticleAdmin } from "../../admin/help";
import { type ActionStatus, useDeletion } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { HELP_ADMIN_TOUR } from "../../tours";
import { AUDIENCE_LABELS } from "../../help";

const route = useRoute();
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

/** The tabs, with how many articles each holds. */
const tabs = computed(() => [
  { source: "faq", title: "FAQ du Club", count: faq.value.length },
  ...readOnly.value.map((section) => ({ ...section, count: section.articles.length })),
]);
/** The tab shown (the address's `source`), the FAQ by default. */
const source = computed(() => tabs.value.find((tab) => tab.source === route.query.source)?.source ?? "faq");
const tabLinks = computed(() =>
  tabs.value.map((tab) => ({
    key: tab.source,
    label: articles.data.value ? `${tab.title}\u00a0(${tab.count})` : tab.title,
    to: tab.source === "faq" ? "/admin/aide/" : { path: "/admin/aide/", query: { source: tab.source } },
  })),
);
const shown = computed(() => readOnly.value.find((section) => section.source === source.value));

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

/** The FAQ articles ticked, for the bulk actions. */
const selected = ref<number[]>([]);
const allSelected = computed(() => faq.value.length > 0 && selected.value.length === faq.value.length);
function toggleAll(): void {
  selected.value = allSelected.value ? [] : faq.value.map((a) => a.id);
}

const BULK = [
  { label: "Publier", icon: "ph-eye", changes: { published: true }, done: "publiée(s)" },
  { label: "Dépublier", icon: "ph-eye-slash", changes: { published: false }, done: "dépubliée(s)" },
  { label: "Mettre en avant", icon: "ph-star", changes: { featured: true }, done: "mise(s) en avant" },
  { label: "Retirer de la mise en avant", icon: "ph-star-half", changes: { featured: false }, done: "retirée(s) de la mise en avant" },
] as const;

async function bulk(action: (typeof BULK)[number]): Promise<void> {
  const ids = [...selected.value];
  await run(
    async () => {
      moveStatus.value = null;
      await apiSend("post", "/help-articles/bulk/", {}, { ids, ...action.changes });
      await articles.refresh();
      selected.value = [];
      moveStatus.value = { ok: true, message: `${ids.length} question(s) ${action.done}.` };
    },
    () => {
      moveStatus.value = { ok: false, message: "La modification a échoué. Rechargez la page." };
    },
  );
}

const feedback = (article: HelpArticleAdmin) => `${article.helpful} oui, ${article.unhelpful} non`;
</script>

<template>
  <PageTour :steps="HELP_ADMIN_TOUR" :ready="!!articles.data.value" />
  <AdminPageHeader title="Aide" icon="ph-lifebuoy">
    <RouterLink to="/admin/aide/recherche/" data-tour="help-search-settings" class="btn btn-sm gap-1">
      <i class="ph ph-magnifying-glass" aria-hidden="true"></i> Recherche
    </RouterLink>
    <RouterLink to="/aide/" class="btn btn-sm gap-1">
      <i class="ph ph-eye" aria-hidden="true"></i> Voir l'aide
    </RouterLink>
    <RouterLink data-tour="help-new" to="/admin/aide/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvelle question
    </RouterLink>
  </AdminPageHeader>
  <ViewSwitch data-tour="help-sources" :model-value="source" label="Sources de l'aide" :items="tabLinks" class="mb-4" />
  <p v-if="source === 'faq'" class="mb-3">
    Les questions écrites ici, pour tout le monde, les MJ ou les admins. Celles publiées et cochées « Discord » sont tenues
    à jour par le bot dans le salon de la FAQ, dans cet ordre.
  </p>
  <p v-else-if="source === 'guide'" class="mb-3">
    Le mode d'emploi de QuestMaster est écrit dans le code et recopié à chaque mise en production : ici, seuls ses
    réglages de recherche changent.
  </p>
  <p v-else class="mb-3">
    Les articles du règlement en vigueur, recopiés à chaque publication pour que la recherche de l'aide et
    <code>/aide</code> les trouvent. Ils se rédigent dans <RouterLink to="/admin/reglement/" class="link">Règlement</RouterLink> ;
    ici, seuls leurs réglages de recherche changent.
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
    <section v-if="source === 'faq'" aria-labelledby="faq-heading" class="mb-6">
      <h2 id="faq-heading" class="sr-only">FAQ du Club</h2>
      <fieldset data-tour="help-bulk" class="flex flex-wrap items-center gap-2 mb-2 min-w-0" aria-label="Actions sur les questions cochées">
        <span class="text-sm text-base-content/70" aria-live="polite">{{ selected.length }} cochée(s)</span>
        <button
          v-for="action in BULK"
          :key="action.label"
          type="button"
          class="btn btn-sm gap-1"
          :disabled="moving || !selected.length"
          @click="bulk(action)"
        >
          <i class="ph" :class="action.icon" aria-hidden="true"></i> {{ action.label }}
        </button>
      </fieldset>
      <div data-tour="help-list" class="card bg-base-100 overflow-x-auto">
        <table class="table table-zebra">
          <thead>
            <tr>
              <th scope="col" class="w-0">
                <input
                  type="checkbox"
                  class="checkbox checkbox-sm"
                  :checked="allSelected"
                  :disabled="!faq.length"
                  aria-label="Cocher toutes les questions"
                  @change="toggleAll"
                />
              </th>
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
              <td>
                <input
                  v-model="selected"
                  type="checkbox"
                  class="checkbox checkbox-sm"
                  :value="article.id"
                  :aria-label="`Cocher ${article.title}`"
                />
              </td>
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
              <td colspan="7"><EmptyState text="Aucune question." /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="shown" :aria-labelledby="`${shown.source}-heading`">
      <h2 :id="`${shown.source}-heading`" class="sr-only">{{ shown.title }}</h2>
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
            <tr v-for="article in shown.articles" :key="article.id">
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
            <tr v-if="!shown.articles.length">
              <td colspan="4"><EmptyState :text="shown.empty" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
