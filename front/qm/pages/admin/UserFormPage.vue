<script setup lang="ts">
/**
 * A member (`/admin/users/<id>/edit`, `users.view`): display name, the date
 * they stopped playing, the right to post games, edited with `users.manage`
 * (read-only otherwise); and every other admin page about them. A Discord id
 * stays a string.
 */
import { computed } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useSession } from "@shared/composables/useSession";

import { useAdminForm } from "../../admin/forms";
import { canOpen } from "../../admin/sections";
import { inactiveSinceInput, inactiveSinceValue } from "../../admin/users";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminSectionLink from "../../components/admin/AdminSectionLink.vue";
import ViewAsButton from "../../components/admin/ViewAsButton.vue";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/users/";

const { session } = useSession();
const moderator = computed(() => canOpen(session.user as Schemas["User"] | null, "moderation.manage"));
const editor = computed(() => canOpen(session.user as Schemas["User"] | null, "users.manage"));

function toForm(user: Schemas["User"] | null) {
  return {
    name: user?.name ?? "",
    inactiveSince: inactiveSinceInput(user?.not_player_as_of ?? null),
    canPostGames: user?.can_post_games ?? true,
  };
}

const { id, row, form, busy, error, submit } = useAdminForm({
  parseId: (raw) => raw,
  // In full: this page is for `users.view` holders.
  load: async (userId) => (await apiGet("/users/{userId}/", { userId })) as Schemas["User"],
  toForm,
  save: (userId, values: ReturnType<typeof toForm>) =>
    apiSend(
      "patch",
      "/users/{userId}/",
      { userId: userId! },
      {
        name: values.name.trim(),
        not_player_as_of: inactiveSinceValue(values.inactiveSince),
        can_post_games: values.canPostGames,
      },
    ),
  list: LIST,
  messages: { created: "Utilisateur mis à jour.", updated: "Utilisateur mis à jour." },
  errors: { name: "Le nom est obligatoire (255 caractères au plus).", not_player_as_of: "La date est invalide." },
});
</script>

<template>
  <AdminPageHeader :title="editor ? 'Éditer un utilisateur' : 'Utilisateur'" icon="ph-user" />
  <LoadStatus
    :state="row.state.value"
    :skeleton="row.data.value ? undefined : 'form'"
    not-found="Utilisateur introuvable."
    failed="Impossible de charger l'utilisateur."
  />
  <form v-if="row.state.value === 'ready' && id !== null" class="space-y-4 max-w-xl" @submit.prevent="submit">
    <p v-if="!editor" role="status" class="alert alert-info text-sm">
      <i class="ph ph-lock-simple" aria-hidden="true"></i>
      <span>Modifier un utilisateur est réservé aux personnes ayant le droit « Modifier les utilisateurs ».</span>
    </p>
    <div class="card bg-base-100 shadow-md">
      <fieldset :disabled="!editor" class="card-body space-y-3">
        <div class="flex flex-col gap-1">
          <label for="discord_id" :class="LABEL">Discord ID</label>
          <input id="discord_id" type="text" class="input input-bordered w-full font-mono" :value="id" readonly />
        </div>
        <div class="flex flex-col gap-1">
          <label for="name" :class="LABEL">Nom</label>
          <input
            id="name"
            v-model="form.name"
            type="text"
            class="input input-bordered w-full"
            maxlength="255"
            required
            autocomplete="off"
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="not_player_as_of" :class="LABEL"
            >Inactif depuis
            <span class="font-normal text-xs text-base-content/70">(laisser vide si actif)</span></label
          >
          <input
            id="not_player_as_of"
            v-model="form.inactiveSince"
            type="datetime-local"
            class="input input-bordered w-full"
          />
        </div>
        <div class="form-control">
          <label for="can_post_games" class="label justify-start gap-3" :class="{ 'cursor-pointer': editor }">
            <input id="can_post_games" v-model="form.canPostGames" type="checkbox" class="checkbox checkbox-primary" />
            <span :class="LABEL" class="mb-0"
              >Autorisé·e à poster des annonces
              <span class="font-normal text-xs text-base-content/70 block"
                >(décocher pour bloquer la création et la publication de parties)</span
              ></span
            >
          </label>
        </div>
      </fieldset>
      <div class="card-body pt-0">
        <div class="flex gap-2 flex-wrap">
          <RouterLink :to="`/admin/users/${id}/games`" class="btn btn-ghost btn-sm gap-1">
            <i class="ph ph-scroll" aria-hidden="true"></i> Voir les annonces
          </RouterLink>
          <RouterLink :to="`/admin/users/${id}/trophies`" class="btn btn-ghost btn-sm gap-1">
            <i class="ph ph-medal" aria-hidden="true"></i> Voir les badges
          </RouterLink>
          <AdminSectionLink v-if="moderator" :href="`/admin/infractions/user/${id}`" class="btn btn-ghost btn-sm gap-1">
            <i class="ph ph-warning-octagon" aria-hidden="true"></i> Voir les infractions
          </AdminSectionLink>
          <ViewAsButton :user-id="id" :name="form.name || id" labelled />
        </div>
      </div>
    </div>
    <AdminFormFooter v-if="editor" :error="error" :busy="busy" :cancel="LIST" />
  </form>
</template>
