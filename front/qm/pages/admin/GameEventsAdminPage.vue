<script setup lang="ts">
/**
 * The games' audit trail (`/admin/game-events/`, `game_event.view`), newest
 * first. Read-only; searched (text, action, user, game, dates) and paginated
 * by the API (the trail is long).
 */
import { computed, watch } from "vue";

import { apiGet } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useResource } from "@shared/composables/useResource";
import { toParisInput } from "@shared/format";
import { fold, type SearchSchema } from "@shared/search/query";

import { ADMIN_PAGE_SIZE } from "../../admin/lists";
import { compactQuery, PERIOD_FIELDS, periodParams, pickedOf, useAdminSearch, valueParam } from "../../admin/search";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import { EVENT_ACTIONS } from "../../gameDetails";

// ── Search: free text, `action:`, `utilisateur:`, `annonce:`, `après:`, `avant:` ──
const actionLabel = (action: string) => fold(EVENT_ACTIONS[action]?.label ?? action).replaceAll(" ", "-");
const SCHEMA: SearchSchema = {
  text: "l'action, la description, l'annonce et l'utilisateur",
  fields: [
    {
      key: "action",
      aliases: ["type"],
      description: "Ce qui a été fait",
      kind: "enum",
      values: Object.keys(EVENT_ACTIONS).map((action) => ({ value: action, label: actionLabel(action), aliases: [action] })),
    },
    { key: "utilisateur", aliases: ["user", "membre", "par", "qui"], description: "Qui a agi (une partie du nom)", kind: "text" },
    { key: "annonce", aliases: ["partie", "jeu", "game"], description: "L'annonce (une partie du nom ou du slug)", kind: "text" },
    ...PERIOD_FIELDS,
  ],
};
const QUICK = [
  { label: "Aujourd'hui", query: "après:aujourdhui" },
  { label: "Cette semaine", query: "après:-7j" },
  { label: "Inscriptions", query: `action:${actionLabel("register")},${actionLabel("unregister")}` },
  { label: "Suppressions", query: `action:${actionLabel("delete")},${actionLabel("delete-session")}` },
  { label: "Alertes", query: `action:${actionLabel("alert")}` },
];
const { page, parsed } = useAdminSearch(() => SCHEMA);
const query = computed(() => ({
  page: page.value,
  per_page: ADMIN_PAGE_SIZE,
  search: parsed.value.text || undefined,
  action: pickedOf(parsed.value, "action"),
  user: valueParam(parsed.value, "utilisateur"),
  game: valueParam(parsed.value, "annonce"),
  ...periodParams(parsed.value),
}));
const events = useResource(() => apiGet("/game-events/", {}, compactQuery(query.value)));
watch(() => JSON.stringify(query.value), () => void events.load());
</script>
<template>
  <AdminPageHeader title="Audit des annonces" icon="ph-clock-counter-clockwise" />
  <AdminSearchBar placeholder="Texte… ou action:inscription utilisateur:… annonce:… après:-7j" :schema="SCHEMA" :quick="QUICK" />
  <LoadStatus :state="events.state.value" :retry="events.load" loading="Chargement de l'audit…" failed="Impossible de charger l'audit des annonces.">
    <!-- Compact rows (table-sm), no buttons. -->
    <template v-if="!events.data.value" #skeleton>
      <SkeletonTable small :rows="10" :columns="5" :actions="false" />
    </template>
  </LoadStatus>
  <template v-if="events.data.value">
    <div class="card bg-base-100 overflow-x-auto">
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
            <td class="whitespace-nowrap"><span class="badge badge-outline badge-sm" :title="event.action">{{ EVENT_ACTIONS[event.action]?.label ?? event.action }}</span></td>
            <td>{{ event.user?.name ?? "—" }}</td>
            <td class="text-xs">
              <RouterLink :to="`/annonces/${event.game.slug}/`" class="link" :title="event.game.name">{{
                event.game.slug
              }}</RouterLink>
            </td>
            <td class="text-sm">{{ event.description ?? "" }}</td>
          </tr>
          <tr v-if="!events.data.value.items.length">
            <td colspan="5"><EmptyState text="Aucun événement." /></td>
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
