<script setup lang="ts">
/**
 * A member's games, drafts included (`/admin/users/<id>/games`, `users.view`):
 * run as GM, played, followed as a spectator. The edit links go to the raw
 * games editor (admins only).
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
import AdminSectionLink from "../../components/admin/AdminSectionLink.vue";

const route = useRoute();
const { session } = useSession();
const admin = computed(() => canOpen(session.user as Schemas["User"] | null, null));

const page = useResource(async () => {
  // A Discord id does not fit a Number: kept as the string it is.
  const userId = String(route.params.id);
  const [user, games] = await Promise.all([
    apiGet("/users/{userId}/", { userId }),
    apiGet("/users/{userId}/games/", { userId }),
  ]);
  return { user, games };
});

const SECTIONS = [
  { key: "gm", icon: "ph-crown", title: "En tant que MJ", empty: "Aucune annonce en tant que MJ." },
  { key: "player", icon: "ph-users", title: "En tant que joueur", empty: "Aucune annonce en tant que joueur." },
  {
    key: "viewer",
    icon: "ph-eye",
    title: "En tant que spectateur·ice",
    empty: "Aucune annonce en tant que spectateur·ice.",
  },
] as const;

const title = computed(() => (page.data.value ? `Annonces de ${page.data.value.user.name}` : "Annonces"));
</script>

<template>
  <AdminPageHeader :title="title" icon="ph-scroll" />
  <RouterLink to="/admin/users/" class="btn btn-ghost btn-sm gap-1 mb-4">
    <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux utilisateurs
  </RouterLink>
  <LoadStatus :state="page.state.value" :retry="page.load" loading="Chargement des annonces…" not-found="Utilisateur introuvable." failed="Impossible de charger les annonces de l'utilisateur.">
    <!-- The three sections (as GM, player, spectator): a heading, a table. -->
    <template v-if="!page.data.value" #skeleton>
      <section v-for="index in 3" :key="index" :class="{ 'mt-8': index > 1 }">
        <div class="text-lg mb-2"><span class="skeleton inline-block align-middle h-5 w-44"></span></div>
        <SkeletonTable two-line :rows="2" :columns="5" />
      </section>
    </template>
  </LoadStatus>
  <template v-if="page.data.value">
    <section v-for="(section, index) in SECTIONS" :key="section.key" :class="{ 'mt-8': index > 0 }">
      <h2 class="text-lg font-bold flex items-center gap-2 mb-2">
        <i class="ph" :class="section.icon" aria-hidden="true"></i> {{ section.title }}
        <span class="badge badge-sm badge-secondary">{{ page.data.value.games[section.key].length }}</span>
      </h2>
      <div class="card bg-base-100 overflow-x-auto">
        <table class="table table-zebra">
          <thead>
            <tr>
              <th scope="col">Nom</th>
              <th scope="col">Type</th>
              <th scope="col">Date</th>
              <th scope="col">Statut</th>
              <th v-if="admin" scope="col" class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="game in page.data.value.games[section.key]" :key="game.id">
              <td>
                <RouterLink :to="`/annonces/${game.slug}/`" class="link link-hover font-semibold">{{
                  game.name
                }}</RouterLink>
                <span class="font-mono text-xs text-base-content/70 block">{{ game.slug }}</span>
              </td>
              <td><span class="badge badge-outline badge-sm">{{ GAME_TYPE_LABELS[game.type] }}</span></td>
              <td class="whitespace-nowrap text-sm">{{ toParisInput(game.date).replace("T", " ") }}</td>
              <td><span class="badge badge-sm">{{ GAME_STATUS_LABELS[game.status] }}</span></td>
              <td v-if="admin" class="text-right">
                <AdminSectionLink
                  :href="`/admin/games/${game.id}/edit`"
                  class="btn btn-ghost btn-xs"
                  :aria-label="`Éditer ${game.name}`"
                  :title="`Éditer ${game.name}`"
                >
                  <i class="ph ph-pencil-simple" aria-hidden="true"></i>
                </AdminSectionLink>
              </td>
            </tr>
            <tr v-if="!page.data.value.games[section.key].length">
              <td :colspan="admin ? 5 : 4"><EmptyState :text="section.empty" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
