<script setup lang="ts">
/**
 * A special event's games, drafts included (`/admin/special-events/<id>/games`,
 * `special_event.manage`). The GM and edit links go to other admin sections,
 * shown to those who may open them.
 */
import { computed } from "vue";
import { useRoute } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";
import { toParisInput } from "@shared/format";

import { GAME_STATUS_LABELS, GAME_TYPE_LABELS } from "../../admin/adminGames";
import { canOpen } from "../../admin/sections";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";

const route = useRoute();
const { session } = useSession();
const user = computed(() => session.user as Schemas["User"] | null);

const page = useResource(async () => {
  const id = Number(route.params.id);
  const [event, games] = await Promise.all([
    apiGet("/special-events/{id}/", { id }),
    apiGet("/special-events/{id}/games/", { id }),
  ]);
  return { event, games };
});

const title = computed(() => {
  const event = page.data.value?.event;
  if (!event) return "Annonces de l'événement";
  return `Annonces de ${[event.emoji, event.name].filter(Boolean).join(" ")}`;
});
</script>

<template>
  <AdminPageHeader :title="title" icon="ph-sparkle" />
  <RouterLink to="/admin/special-events/" class="btn btn-ghost btn-sm gap-1 mb-4">
    <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux événements
  </RouterLink>
  <LoadStatus :state="page.state.value" :retry="page.load" loading="Chargement des annonces…" not-found="Événement introuvable." failed="Impossible de charger les annonces de l'événement.">
    <!-- The "Annonces" heading, then a game per row (name, slug under it). -->
    <template v-if="!page.data.value" #skeleton>
      <div class="text-lg mb-2"><span class="skeleton inline-block align-middle h-5 w-32"></span></div>
      <SkeletonTable two-line :rows="4" :columns="6" />
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <h2 class="text-lg font-bold flex items-center gap-2 mb-2">
      <i class="ph ph-scroll" aria-hidden="true"></i> Annonces
      <span class="badge badge-sm badge-secondary">{{ page.data.value.games.length }}</span>
    </h2>
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Nom</th>
            <th scope="col">MJ</th>
            <th scope="col">Type</th>
            <th scope="col">Date</th>
            <th scope="col">Statut</th>
            <th v-if="canOpen(user, null)" scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="game in page.data.value.games" :key="game.id">
            <td>
              <a
                :href="`/annonces/${game.slug}/`"
                class="link link-hover font-semibold"
                target="_blank"
                rel="noopener"
                >{{ game.name }}<span class="sr-only"> (nouvel onglet)</span></a
              >
              <span class="font-mono text-xs text-base-content/70 block">{{ game.slug }}</span>
            </td>
            <td>
              <template v-if="game.gm">
                <RouterLink
                  v-if="canOpen(user, 'users.view')"
                  :to="`/admin/users/${game.gm.id}/games`"
                  class="link link-hover"
                  >{{ game.gm.name }}</RouterLink
                >
                <template v-else>{{ game.gm.name }}</template>
              </template>
              <template v-else>—</template>
            </td>
            <td><span class="badge badge-outline badge-sm">{{ GAME_TYPE_LABELS[game.type] }}</span></td>
            <td class="whitespace-nowrap text-sm">{{ toParisInput(game.date).replace("T", " ") }}</td>
            <td><span class="badge badge-sm">{{ GAME_STATUS_LABELS[game.status] }}</span></td>
            <td v-if="canOpen(user, null)" class="text-right">
              <a
                :href="`/admin/games/${game.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${game.name}`"
                :title="`Éditer ${game.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </a>
            </td>
          </tr>
          <tr v-if="!page.data.value.games.length">
            <td :colspan="canOpen(user, null) ? 6 : 5"><EmptyState text="Aucune annonce pour cet événement." /></td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>
