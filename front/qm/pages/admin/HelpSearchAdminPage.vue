<script setup lang="ts">
/**
 * The help centre's search (`/admin/aide/recherche/`, `help.manage`): the club's synonyms, a box
 * to try a question, the questions nothing answered and the answers that did not help. Without
 * any member's name. Each article's other wordings are set on its own page.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import { formatDate } from "@shared/format";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { HELP_LIMITS } from "../../admin/help";
import { type ActionStatus, useDeletion } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { HINT, LABEL, LABEL_NOTE } from "@shared/forms";


// -- The club's synonyms -------------------------------------------------------
const settings = useResource(() => apiGet("/help-settings/"));
const synonyms = ref("");
watch(settings.data, (data) => {
  if (data) synonyms.value = data.synonyms;
});
const { busy: saving, run: runSave } = useAction();
const saveStatus = ref<ActionStatus | null>(null);

async function saveSynonyms(): Promise<void> {
  await runSave(
    async () => {
      saveStatus.value = null;
      const saved = await apiSend("put", "/help-settings/", {}, { synonyms: synonyms.value });
      synonyms.value = saved.synonyms;
      saveStatus.value = { ok: true, message: "Synonymes enregistrés : ils s'appliquent déjà." };
    },
    () => {
      saveStatus.value = { ok: false, message: `Les synonymes tiennent en ${HELP_LIMITS.synonyms} caractères.` };
    },
  );
}

// -- Try a question --------------------------------------------------------------
const tried = ref("");
const question = ref("");
const hits = useResource(() => apiGet("/help-settings/try/", {}, { q: question.value }), { immediate: false });
function tryQuestion(): void {
  question.value = tried.value.trim();
  if (question.value) void hits.load();
}

// -- What the search missed ------------------------------------------------------
const unanswered = useResource(() => apiGet("/help-unanswered/"));
const forget = useDeletion(
  (row: { id: number }) => apiSend("delete", "/help-unanswered/{id}/", { id: row.id }),
  unanswered.refresh,
  { done: "Question retirée de la liste.", failed: "La question n'a pas pu être retirée." },
);

const articles = useResource(() => apiGet("/help-articles/"));
const unhelpful = computed(() =>
  (articles.data.value ?? [])
    .filter((article) => article.unhelpful > 0)
    .sort((a, b) => b.unhelpful - a.unhelpful),
);
</script>

<template>
  <AdminPageHeader title="Recherche de l'aide" icon="ph-magnifying-glass">
    <RouterLink to="/admin/aide/" class="btn btn-sm gap-1">
      <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux articles
    </RouterLink>
  </AdminPageHeader>
  <p class="mb-4">
    La recherche de l'aide sert la page <RouterLink to="/aide/" class="link">/aide/</RouterLink>, la recherche rapide de
    l'en-tête et <code>/aide</code> sur Discord. Elle ignore les accents et les majuscules, trouve un article dès qu'un mot
    y figure, et classe d'abord ceux dont la question ou une formulation contient les mots tapés.
  </p>

  <section class="card bg-base-100 max-w-2xl mb-6" aria-labelledby="synonyms-heading">
    <form class="card-body space-y-3" @submit.prevent="saveSynonyms">
      <h2 id="synonyms-heading" class="font-bold text-lg">Synonymes du club</h2>
      <AdminActionStatus :status="saveStatus" />
      <LoadStatus :state="settings.state.value" :retry="settings.load" failed="Impossible de charger les synonymes." />
      <div class="flex flex-col gap-1">
        <label for="synonyms" :class="LABEL">Un groupe par ligne, les mots séparés par des virgules</label>
        <textarea
          id="synonyms"
          v-model="synonyms"
          rows="6"
          class="textarea w-full"
          :maxlength="HELP_LIMITS.synonyms"
          placeholder="MJ, meneur, meneuse, maître du jeu&#10;OS, one-shot"
          aria-describedby="synonyms-hint"
        ></textarea>
        <p id="synonyms-hint" :class="HINT">
          Un mot tapé cherche aussi les autres de son groupe. Pour les mots d'un seul article, préférez ses formulations.
        </p>
      </div>
      <div>
        <button type="submit" class="btn btn-primary btn-sm" :disabled="saving || settings.state.value !== 'ready'">
          Enregistrer
        </button>
      </div>
    </form>
  </section>

  <section class="card bg-base-100 max-w-2xl mb-6" aria-labelledby="try-heading">
    <div class="card-body space-y-3">
      <h2 id="try-heading" class="font-bold text-lg">Essayer une question</h2>
      <form class="flex flex-wrap gap-2 items-end" @submit.prevent="tryQuestion">
        <div class="flex flex-col gap-1 grow">
          <label for="try" :class="LABEL">Question</label>
          <input id="try" v-model="tried" type="search" class="input w-full" autocomplete="off" />
        </div>
        <button type="submit" class="btn btn-sm">Chercher</button>
      </form>
      <p :class="HINT">Les brouillons comptent ici ; rien n'est enregistré.</p>
      <div v-if="question" aria-live="polite">
        <LoadStatus :state="hits.state.value" :retry="hits.load" failed="La recherche n'a pas abouti." />
        <ol v-if="hits.data.value?.length" class="list-decimal pl-6 space-y-1">
          <li v-for="hit in hits.data.value" :key="hit.slug">
            <RouterLink :to="`/admin/aide/${hit.id}/edit`" class="link">{{ hit.title }}</RouterLink>
            <span :class="LABEL_NOTE"> · score {{ hit.rank }}{{ hit.published ? "" : " · brouillon" }}</span>
          </li>
        </ol>
        <EmptyState v-else-if="hits.state.value === 'ready'" section :text="`Aucun article ne répond à « ${question} ».`" />
      </div>
    </div>
  </section>

  <section class="mb-6" aria-labelledby="unanswered-heading">
    <h2 id="unanswered-heading" class="font-bold text-lg mb-2">Recherches sans réponse</h2>
    <p :class="[HINT, 'mb-2']">
      Sans le nom de qui les a tapées, gardées 6 mois après la dernière fois. Une formulation à ajouter à un article, ou
      une question à écrire ? Retirez-la ensuite de la liste.
    </p>
    <AdminActionStatus :status="forget.status.value" />
    <LoadStatus
      :state="unanswered.state.value"
      :retry="unanswered.load"
      :skeleton="unanswered.data.value ? undefined : 'table'"
      failed="Impossible de charger les recherches sans réponse."
    />
    <div v-if="unanswered.data.value" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Question</th>
            <th scope="col">Fois</th>
            <th scope="col">Dernière</th>
            <th scope="col" class="text-right">Action</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in unanswered.data.value" :key="row.id">
            <td>{{ row.example }}</td>
            <td>{{ row.count }}</td>
            <td class="whitespace-nowrap">{{ formatDate(row.last_at, "short") }}</td>
            <td class="text-right">
              <button
                type="button"
                class="btn btn-ghost btn-xs"
                :disabled="forget.busy.value"
                :aria-label="`Retirer « ${row.example} » de la liste`"
                @click="forget.run(row)"
              >
                <i class="ph ph-check" aria-hidden="true"></i> Marquer traitée
              </button>
            </td>
          </tr>
          <tr v-if="!unanswered.data.value.length">
            <td colspan="4"><EmptyState text="Aucune recherche sans réponse." /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <section aria-labelledby="unhelpful-heading">
    <h2 id="unhelpful-heading" class="font-bold text-lg mb-2">Réponses jugées peu utiles</h2>
    <p :class="[HINT, 'mb-2']">« Cette réponse vous a-t-elle aidé ? » : les articles qui ont reçu des « non ».</p>
    <LoadStatus :state="articles.state.value" :retry="articles.load" failed="Impossible de charger les avis." />
    <div v-if="articles.data.value" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Article</th>
            <th scope="col">Oui</th>
            <th scope="col">Non</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="article in unhelpful" :key="article.id">
            <td>
              <RouterLink :to="`/admin/aide/${article.id}/edit`" class="link">{{ article.title }}</RouterLink>
            </td>
            <td>{{ article.helpful }}</td>
            <td>{{ article.unhelpful }}</td>
          </tr>
          <tr v-if="!unhelpful.length">
            <td colspan="3"><EmptyState text="Aucun « non » pour l'instant." /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
