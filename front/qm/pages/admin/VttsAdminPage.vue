<script setup lang="ts">
/** The VTTs' admin list (`/admin/vtts/`, `vtt.manage`): search, edit, delete. */
import { computed } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import { matchesSearch, paginate, useDeletion, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const { search, page } = useListQuery();
const vtts = useResource(() => apiGet("/vtts/"));
const shown = computed(() =>
  paginate(
    (vtts.data.value ?? []).filter((vtt) => matchesSearch(search.value, vtt.id, vtt.name)),
    page.value,
  ),
);

const deletion = useDeletion(
  (vtt: Schemas["Vtt"]) => apiSend("delete", "/vtts/{id}/", { id: vtt.id }),
  vtts.refresh,
  { done: "VTT supprimé.", inUse: "Ce VTT est utilisé par des annonces : il ne peut pas être supprimé." },
);
</script>

<template>
  <AdminPageHeader title="VTTs" icon="ph-desktop">
    <RouterLink to="/admin/vtts/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau VTT
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar placeholder="Rechercher par ID ou nom…" />
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus :state="vtts.state.value" :retry="vtts.load" :skeleton="vtts.data.value ? undefined : 'table'" loading="Chargement des VTTs…" failed="Impossible de charger les VTTs." />
  <template v-if="vtts.data.value">
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Nom</th>
            <th scope="col">Icône</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="vtt in shown.items" :key="vtt.id">
            <td>{{ vtt.id }}</td>
            <td>{{ vtt.name }}</td>
            <td class="text-xs text-base-content/70 break-all">{{ vtt.icon || "—" }}</td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/vtts/${vtt.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${vtt.name}`"
                :title="`Éditer ${vtt.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton :name="vtt.name" :busy="deletion.busy.value" @confirm="deletion.run(vtt)" />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="4"><EmptyState text="Aucun VTT." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des VTTs" />
  </template>
</template>
