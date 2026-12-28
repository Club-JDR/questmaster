<script setup lang="ts">
/**
 * The badge definitions' admin list (`/admin/trophies/`, `trophy.manage`): searched by
 * id or name, filtered on being cumulative or illustrated (`cumulable:oui`); edit, delete.
 */
import { computed } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import type { SearchSchema } from "@shared/search/query";

import { matchesSearch, paginate, useDeletion } from "../../admin/lists";
import { matchesFilters, useAdminSearch, yesNoField } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const SCHEMA: SearchSchema = {
  text: "l'id et le nom du badge",
  fields: [
    yesNoField("cumulable", "Peut être reçu plusieurs fois (non : badge unique)", ["cumulables", "unique"]),
    yesNoField("illustration", "A une image", ["image", "icone"]),
  ],
};
const QUICK = [
  { label: "Cumulables", query: "cumulable:oui" },
  { label: "Uniques", query: "cumulable:non" },
  { label: "Sans illustration", query: "illustration:non" },
];
const { page, parsed } = useAdminSearch(() => SCHEMA);
const trophies = useResource(() => apiGet("/trophies/"));
const shown = computed(() =>
  paginate(
    (trophies.data.value ?? []).filter(
      (trophy) =>
        matchesSearch(parsed.value.text, trophy.id, trophy.name) &&
        matchesFilters(parsed.value, trophy, {
          cumulable: (row) => !row.unique,
          illustration: (row) => Boolean(row.icon?.trim()),
        }),
    ),
    page.value,
  ),
);

const deletion = useDeletion(
  (trophy: Schemas["Trophy"]) => apiSend("delete", "/trophies/{trophyId}/", { trophyId: trophy.id }),
  trophies.refresh,
  {
    done: "Badge supprimé.",
    inUse: "Des membres possèdent ce badge : retirez-le-leur avant de le supprimer.",
  },
);
</script>

<template>
  <AdminPageHeader title="Badges" icon="ph-trophy">
    <RouterLink to="/admin/trophies/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau badge
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar placeholder="ID, nom… ou cumulable:oui illustration:non" :schema="SCHEMA" :quick="QUICK" />
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="trophies.state.value" :retry="trophies.load"
    :skeleton="trophies.data.value ? undefined : 'table'"
    loading="Chargement des badges…"
    failed="Impossible de charger les badges."
  />
  <template v-if="trophies.data.value">
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Nom</th>
            <th scope="col">Unique</th>
            <th scope="col">Icône</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="trophy in shown.items" :key="trophy.id">
            <td>{{ trophy.id }}</td>
            <td>{{ trophy.name }}</td>
            <td>
              <span v-if="trophy.unique" class="badge badge-info badge-sm">Unique</span>
              <span v-else class="badge badge-sm">Cumulable</span>
            </td>
            <td class="text-xs text-base-content/70 break-all">{{ trophy.icon || "—" }}</td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/trophies/${trophy.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${trophy.name}`"
                :title="`Éditer ${trophy.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton :name="trophy.name" :busy="deletion.busy.value" @confirm="deletion.run(trophy)" />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="5"><EmptyState text="Aucun badge." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des badges" />
  </template>
</template>
