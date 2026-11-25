<script setup lang="ts">
/** The systems' admin list (`/admin/systems/`, `system.manage`): search, edit, delete. */
import { computed } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import { matchesSearch, paginate, useDeletion, useListQuery } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const { search, page } = useListQuery();
const systems = useResource(() => apiGet("/systems/"));
const shown = computed(() =>
  paginate(
    (systems.data.value ?? []).filter((system) => matchesSearch(search.value, system.id, system.name)),
    page.value,
  ),
);

const deletion = useDeletion(
  (system: Schemas["System"]) => apiSend("delete", "/systems/{id}/", { id: system.id }),
  systems.refresh,
  {
    done: "Système supprimé.",
    inUse: "Ce système est utilisé par des annonces : il ne peut pas être supprimé.",
  },
);
</script>

<template>
  <AdminPageHeader title="Systèmes" icon="ph-cube">
    <RouterLink to="/admin/systems/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouveau système
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar placeholder="Rechercher par ID ou nom…" />
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="systems.state.value"
    :skeleton="systems.data.value ? undefined : 'table'"
    loading="Chargement des systèmes…"
    failed="Impossible de charger les systèmes."
  />
  <template v-if="systems.data.value">
    <div class="card bg-base-100 shadow-md overflow-x-auto">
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
          <tr v-for="system in shown.items" :key="system.id">
            <td>{{ system.id }}</td>
            <td>{{ system.name }}</td>
            <td class="text-xs text-base-content/70 break-all">{{ system.icon || "—" }}</td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/systems/${system.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${system.name}`"
                :title="`Éditer ${system.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton :name="system.name" :busy="deletion.busy.value" @confirm="deletion.run(system)" />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="4" class="text-center text-base-content/70 py-6">Aucun système.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des systèmes" />
  </template>
</template>
