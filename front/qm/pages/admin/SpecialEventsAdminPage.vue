<script setup lang="ts">
/**
 * The special events' admin list (`/admin/special-events/`, `special_event.manage`),
 * searched by name and filtered on whether they are active (`actif:oui`).
 */
import { computed } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { hexColor } from "@shared/format";
import type { SearchSchema } from "@shared/search/query";

import { matchesSearch, paginate, useDeletion } from "../../admin/lists";
import { matchesFilters, useAdminSearch, yesNoField } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";

const SCHEMA: SearchSchema = {
  text: "le nom de l'événement",
  fields: [yesNoField("actif", "Actif : proposé pour les annonces", ["active", "actifs"])],
};
const QUICK = [
  { label: "Actifs", query: "actif:oui" },
  { label: "Inactifs", query: "actif:non" },
];
const { page, parsed } = useAdminSearch(() => SCHEMA);
const events = useResource(() => apiGet("/special-events/"));
const shown = computed(() =>
  paginate(
    (events.data.value ?? []).filter(
      (event) =>
        matchesSearch(parsed.value.text, "", event.name) &&
        matchesFilters(parsed.value, event, { actif: (row) => row.active }),
    ),
    page.value,
  ),
);

const deletion = useDeletion(
  (event: Schemas["SpecialEvent"]) => apiSend("delete", "/special-events/{id}/", { id: event.id }),
  events.refresh,
  {
    done: "Événement supprimé.",
    inUse: "Cet événement a des annonces : il ne peut pas être supprimé. Désactivez-le ou retirez-en les annonces.",
  },
);
</script>

<template>
  <AdminPageHeader title="Événements" icon="ph-sparkle">
    <RouterLink to="/admin/special-events/new" class="btn btn-primary btn-sm gap-1">
      <i class="ph ph-plus" aria-hidden="true"></i> Nouvel événement
    </RouterLink>
  </AdminPageHeader>
  <AdminSearchBar placeholder="Nom… ou actif:oui" :schema="SCHEMA" :quick="QUICK" />
  <AdminActionStatus :status="deletion.status.value" />
  <LoadStatus
    :state="events.state.value" :retry="events.load"
    :skeleton="events.data.value ? undefined : 'table'"
    loading="Chargement des événements…"
    failed="Impossible de charger les événements."
  />
  <template v-if="events.data.value">
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Nom</th>
            <th scope="col">Emoji</th>
            <th scope="col">Couleur</th>
            <th scope="col">Actif</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="event in shown.items" :key="event.id">
            <td>{{ event.name }}</td>
            <td class="text-lg">{{ event.emoji || "—" }}</td>
            <td>
              <span v-if="event.color !== null" class="inline-flex items-center gap-2">
                <span
                  class="w-5 h-5 rounded border border-base-300"
                  :style="{ backgroundColor: hexColor(event.color) ?? undefined }"
                  aria-hidden="true"
                ></span>
                <span class="font-mono text-xs">{{ hexColor(event.color) ?? undefined }}</span>
              </span>
              <template v-else>—</template>
            </td>
            <td>
              <span class="badge badge-sm" :class="{ 'badge-success': event.active }">{{
                event.active ? "Oui" : "Non"
              }}</span>
            </td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/special-events/${event.id}/games`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Annonces de ${event.name}`"
                :title="`Annonces de ${event.name}`"
              >
                <i class="ph ph-scroll" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink
                :to="`/admin/special-events/${event.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${event.name}`"
                :title="`Éditer ${event.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton :name="event.name" :busy="deletion.busy.value" @confirm="deletion.run(event)" />
            </td>
          </tr>
          <tr v-if="!shown.items.length">
            <td colspan="5"><EmptyState text="Aucun événement." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager :page="shown.page" :pages="shown.pages" :total="shown.total" label="Pages des événements" />
  </template>
</template>
