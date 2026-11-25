<script setup lang="ts">
/**
 * The games' audit trail (`/admin/game-events/`, `game_event.view`), newest
 * first. Read-only; searched and paginated by the API (the trail is long).
 */
import { watch } from "vue";

import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { toParisInput } from "@shared/format";

import { ADMIN_PAGE_SIZE, useListQuery } from "../../admin/lists";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";

const { search, page } = useListQuery();
const events = useResource(() =>
  apiGet(
    "/game-events/",
    {},
    { page: page.value, per_page: ADMIN_PAGE_SIZE, ...(search.value ? { search: search.value } : {}) },
  ),
);
watch([search, page], () => void events.load());
</script>

<template>
  <AdminPageHeader title="Audit des annonces" icon="ph-scroll" />
  <AdminSearchBar placeholder="Rechercher (action, annonce, utilisateur…)" />
  <LoadStatus
    :state="events.state.value"
    :skeleton="events.data.value ? undefined : 'table'"
    loading="Chargement de l'audit…"
    failed="Impossible de charger l'audit des annonces."
  />
  <template v-if="events.data.value">
    <div class="card bg-base-100 shadow-md overflow-x-auto">
      <table class="table table-zebra table-sm">
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Action</th>
            <th scope="col">Utilisateur</th>
            <th scope="col">Annonce</th>
            <th scope="col">Détails</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="event in events.data.value.items" :key="event.id">
            <td class="whitespace-nowrap font-mono text-xs">{{ toParisInput(event.timestamp).replace("T", " ") }}</td>
            <td class="whitespace-nowrap"><span class="badge badge-outline badge-sm">{{ event.action }}</span></td>
            <td>{{ event.user?.name ?? "—" }}</td>
            <td class="text-xs">
              <RouterLink :to="`/annonces/${event.game.slug}/`" class="link" :title="event.game.name">{{
                event.game.slug
              }}</RouterLink>
            </td>
            <td class="text-sm">{{ event.description ?? "" }}</td>
          </tr>
          <tr v-if="!events.data.value.items.length">
            <td colspan="5" class="text-center text-base-content/70 py-6">Aucun événement.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="events.data.value.page"
      :pages="events.data.value.pages"
      :total="events.data.value.total"
      label="Pages de l'audit"
    />
  </template>
</template>
