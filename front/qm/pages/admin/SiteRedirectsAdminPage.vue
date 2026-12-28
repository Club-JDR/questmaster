<script setup lang="ts">
/**
 * The public site's redirections (`/admin/site/redirects/`, `site.edit`): an
 * unknown address of the site goes to its destination. Created on the same
 * page (`site.publish`: they change what visitors see); renaming a published
 * content adds one by itself.
 */
import { computed, ref, watch } from "vue";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { fromNaiveUtc, toParisInput } from "@shared/format";

import { adminError, ADMIN_PAGE_SIZE, useDeletion, useListQuery, type ActionStatus } from "../../admin/lists";
import { canOpen } from "../../admin/sections";
import { CONTENT_CODE_ERRORS, CONTENT_FIELD_ERRORS } from "../../admin/site";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { LABEL } from "@shared/forms";

type Redirect = Schemas["SiteRedirect"];

const dateTime = (naiveUtc: string) => toParisInput(fromNaiveUtc(naiveUtc)).replace("T", " ");
const STATUS_CODES = [301, 302] as const;

const { session } = useSession();
const canPublish = computed(() => canOpen(session.user as Schemas["User"] | null, "site.publish"));

const { search, page } = useListQuery();
const redirects = useResource(() =>
  apiGet("/site/redirects/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE, ...(search.value ? { search: search.value } : {}) }),
);
watch([search, page], () => void redirects.load());

const form = ref({ sourcePath: "", targetUrl: "", statusCode: 301 as (typeof STATUS_CODES)[number] });
const { busy, run } = useAction();
const outcome = ref<ActionStatus | null>(null);

async function create(): Promise<void> {
  await run(
    async () => {
      outcome.value = null;
      await apiSend(
        "post",
        "/site/redirects/",
        {},
        { source_path: form.value.sourcePath.trim(), target_url: form.value.targetUrl.trim(), status_code: form.value.statusCode },
      );
      outcome.value = { ok: true, message: "Redirection créée." };
      form.value = { sourcePath: "", targetUrl: "", statusCode: 301 };
      await redirects.refresh();
    },
    (error) => {
      outcome.value = {
        ok: false,
        message:
          error instanceof ApiError && CONTENT_CODE_ERRORS[error.code]
            ? CONTENT_CODE_ERRORS[error.code]!
            : adminError(error, CONTENT_FIELD_ERRORS, "Les informations saisies sont invalides."),
      };
    },
  );
}

const deletion = useDeletion(
  (row: Redirect) => apiSend("delete", "/site/redirects/{redirectId}/", { redirectId: row.id }),
  redirects.refresh,
  { done: "Redirection supprimée." },
);
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});
</script>

<template>
  <AdminPageHeader title="Redirections du site" icon="ph-arrow-bend-up-right" />
  <p class="text-sm text-base-content/70 mb-4 max-w-3xl">
    Une adresse inconnue du site est redirigée vers sa destination. Renommer une page ou une actualité publiée crée
    automatiquement une redirection permanente (301) depuis son ancienne adresse. Le nombre de visites suivies est mis
    à jour toutes les dix minutes.
  </p>
  <AdminActionStatus :status="outcome" />
  <p v-if="!canPublish" role="status" class="alert alert-info text-sm mb-4">
    <i class="ph ph-lock-simple" aria-hidden="true"></i>
    <span>Ajouter ou supprimer une redirection est réservé aux personnes ayant le droit « Publier le contenu du site ».</span>
  </p>
  <div v-if="canPublish" class="card bg-base-100 mb-4">
    <form id="redirect-form" class="card-body grid gap-3 md:grid-cols-[1fr_1fr_auto_auto] md:items-end" @submit.prevent="create">
      <div class="flex flex-col gap-1">
        <label for="source_path" :class="LABEL">Ancienne adresse</label>
        <input
          id="source_path"
          v-model="form.sourcePath"
          type="text"
          class="input input-bordered w-full"
          placeholder="/2023/05/mon-article/"
          required
          autocomplete="off"
        />
      </div>
      <div class="flex flex-col gap-1">
        <label for="target_url" :class="LABEL">Destination</label>
        <input
          id="target_url"
          v-model="form.targetUrl"
          type="text"
          class="input input-bordered w-full"
          placeholder="/actualites/mon-article/"
          required
          autocomplete="off"
        />
      </div>
      <div class="flex flex-col gap-1">
        <label for="status_code" :class="LABEL">Type</label>
        <select id="status_code" v-model.number="form.statusCode" class="select select-bordered">
          <option v-for="code in STATUS_CODES" :key="code" :value="code">
            {{ code }} · {{ code === 301 ? "permanente" : "temporaire" }}
          </option>
        </select>
      </div>
      <button type="submit" class="btn btn-primary" :disabled="busy">Ajouter</button>
    </form>
  </div>
  <AdminSearchBar placeholder="Rechercher une adresse…" />
  <LoadStatus :state="redirects.state.value" :retry="redirects.load" :skeleton="redirects.data.value ? undefined : 'table'" loading="Chargement des redirections…" failed="Impossible de charger les redirections." />
  <template v-if="redirects.data.value">
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Ancienne adresse</th>
            <th scope="col">Destination</th>
            <th scope="col">Type</th>
            <th scope="col">Créée</th>
            <th scope="col">Suivie</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in redirects.data.value.items" :key="row.id">
            <td class="text-xs break-all">{{ row.source_path }}</td>
            <td class="text-xs break-all">{{ row.target_url }}</td>
            <td>{{ row.status_code }}</td>
            <td class="text-xs whitespace-nowrap">{{ dateTime(row.created_at) }}</td>
            <td class="text-xs whitespace-nowrap">
              {{ row.hits }} fois<template v-if="row.last_hit_at"
                ><br /><span class="text-base-content/70">dernière : {{ dateTime(row.last_hit_at) }}</span></template
              >
            </td>
            <td class="text-right">
              <DeleteButton
                v-if="canPublish"
                :name="`la redirection de ${row.source_path}`"
                :busy="deletion.busy.value"
                @confirm="deletion.run(row)"
              />
            </td>
          </tr>
          <tr v-if="!redirects.data.value.items.length">
            <td colspan="6"><EmptyState text="Aucune redirection." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="redirects.data.value.page"
      :pages="redirects.data.value.pages"
      :total="redirects.data.value.total"
      label="Pages des redirections"
    />
  </template>
</template>
