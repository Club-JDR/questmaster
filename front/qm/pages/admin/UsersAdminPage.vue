<script setup lang="ts">
/**
 * The members (`/admin/users/`, `users.view`), searched and paginated by the
 * API: each one's games, badges, moderation history (to moderators) and
 * edit page.
 */
import { computed, watch } from "vue";

import { apiGet, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { useSession } from "@shared/composables/useSession";

import { canOpen } from "../../admin/sections";
import { ADMIN_PAGE_SIZE, useListQuery } from "../../admin/lists";
import { formatInactiveSince } from "../../admin/users";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import AdminSectionLink from "../../components/admin/AdminSectionLink.vue";
import ViewAsButton from "../../components/admin/ViewAsButton.vue";

const { session } = useSession();
const moderator = computed(() => canOpen(session.user as Schemas["User"] | null, "moderation.manage"));

const { search, page } = useListQuery();
const users = useResource(() =>
  apiGet("/users/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE, ...(search.value ? { search: search.value } : {}) }),
);
watch([search, page], () => void users.load());

const ACTION = "btn btn-ghost btn-xs";
</script>

<template>
  <AdminPageHeader title="Utilisateurs" icon="ph-users" />
  <AdminSearchBar placeholder="Rechercher par ID, nom ou pseudo…" />
  <LoadStatus :state="users.state.value" :retry="users.load" :skeleton="users.data.value ? undefined : 'table'" loading="Chargement des utilisateurs…" failed="Impossible de charger les utilisateurs." />
  <template v-if="users.data.value">
    <div class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Discord ID</th>
            <th scope="col">Nom</th>
            <th scope="col">Inactif depuis</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="user in users.data.value.items" :key="user.id">
            <td class="font-mono text-xs">{{ user.id }}</td>
            <td>{{ user.name }}</td>
            <td>
              <span v-if="user.not_player_as_of" class="badge badge-warning badge-sm">{{
                formatInactiveSince(user.not_player_as_of)
              }}</span>
              <span v-else class="badge badge-success badge-sm">Actif</span>
            </td>
            <td class="text-right whitespace-nowrap">
              <RouterLink
                :to="`/admin/users/${user.id}/games`"
                :class="ACTION"
                :aria-label="`Annonces de ${user.name}`"
                :title="`Annonces de ${user.name}`"
              >
                <i class="ph ph-scroll" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink
                :to="`/admin/users/${user.id}/trophies`"
                :class="ACTION"
                :aria-label="`Badges de ${user.name}`"
                :title="`Badges de ${user.name}`"
              >
                <i class="ph ph-trophy" aria-hidden="true"></i>
              </RouterLink>
              <AdminSectionLink
                v-if="moderator"
                :href="`/admin/infractions/user/${user.id}`"
                :class="ACTION"
                :aria-label="`Infractions de ${user.name}`"
                :title="`Infractions de ${user.name}`"
              >
                <i class="ph ph-warning-octagon" aria-hidden="true"></i>
              </AdminSectionLink>
              <ViewAsButton :user-id="user.id" :name="user.name" />
              <RouterLink
                :to="`/admin/users/${user.id}/edit`"
                :class="ACTION"
                :aria-label="`Éditer ${user.name}`"
                :title="`Éditer ${user.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
            </td>
          </tr>
          <tr v-if="!users.data.value.items.length">
            <td colspan="4"><EmptyState text="Aucun utilisateur." /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="users.data.value.page"
      :pages="users.data.value.pages"
      :total="users.data.value.total"
      label="Pages des utilisateurs"
    />
  </template>
</template>
