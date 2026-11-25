<script setup lang="ts">
/**
 * Every game, drafts included (`/admin/games/`, admins only), newest first,
 * searched and paginated by the API: the raw editor, an archived game's
 * badges awarded or taken back, and deletion (database only).
 */
import { ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { toParisInput } from "@shared/format";

import { TROPHY_ERRORS } from "../../admin/adminGames";
import { ADMIN_PAGE_SIZE, useDeletion, useListQuery, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { actionError } from "../../gameDetails";

type Row = Schemas["AdminGameRow"];

const { search, page } = useListQuery();
const games = useResource(() =>
  apiGet("/admin/games/", {}, { page: page.value, per_page: ADMIN_PAGE_SIZE, ...(search.value ? { search: search.value } : {}) }),
);
watch([search, page], () => void games.load());

const outcome = ref<ActionStatus | null>(null);
const deletion = useDeletion(
  (game: Row) => apiSend("delete", "/games/{slug}/", { slug: game.slug }),
  games.refresh,
  { done: "Annonce supprimée." },
);
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});

// ── Badges of an archived game ──
const badgeGame = ref<Row | null>(null);
const badgesOpen = ref(false);
const { busy: badgesBusy, run: runBadges } = useAction();
function askBadges(game: Row): void {
  badgeGame.value = game;
  badgesOpen.value = true;
}
async function toggleBadges(): Promise<void> {
  const game = badgeGame.value;
  if (!game || badgesBusy.value) return;
  badgesOpen.value = false;
  await runBadges(
    async () => {
      outcome.value = null;
      const revoke = game.trophies_awarded;
      await apiSend("post", revoke ? "/games/{slug}/trophies/revoke/" : "/games/{slug}/trophies/award/", { slug: game.slug });
      outcome.value = { ok: true, message: revoke ? "Badges retirés." : "Badges distribués." };
      await games.refresh();
    },
    (error) => {
      outcome.value = { ok: false, message: actionError(error, "L'opération sur les badges a échoué.", TROPHY_ERRORS) };
    },
  );
}

function when(game: Row): string {
  return toParisInput(game.date).replace("T", " ");
}
</script>

<template>
  <AdminPageHeader title="Annonces" icon="ph-scroll" />
  <AdminSearchBar placeholder="Rechercher par nom ou slug…" />
  <AdminActionStatus :status="outcome" />
  <LoadStatus :state="games.state.value" :skeleton="games.data.value ? undefined : 'table'" loading="Chargement des annonces…" failed="Impossible de charger les annonces." />
  <template v-if="games.data.value">
    <div class="card bg-base-100 shadow-md overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Nom</th>
            <th scope="col">MJ</th>
            <th scope="col">Type</th>
            <th scope="col">Date</th>
            <th scope="col">Statut</th>
            <th scope="col" class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="game in games.data.value.items" :key="game.id">
            <td>
              <RouterLink :to="`/annonces/${game.slug}/`" class="link link-hover font-semibold">{{ game.name }}</RouterLink>
              <span class="font-mono text-xs text-base-content/70 block">{{ game.slug }}</span>
            </td>
            <td>
              <RouterLink v-if="game.gm" :to="`/admin/users/${game.gm.id}/games`" class="link link-hover">{{
                game.gm.name
              }}</RouterLink>
              <template v-else>—</template>
            </td>
            <td><span class="badge badge-outline badge-sm">{{ game.type }}</span></td>
            <td class="whitespace-nowrap text-sm">{{ when(game) }}</td>
            <td><span class="badge badge-sm">{{ game.status }}</span></td>
            <td class="text-right whitespace-nowrap">
              <button
                v-if="game.status === 'archived'"
                type="button"
                class="btn btn-ghost btn-xs"
                :class="{ 'text-success-accent': game.trophies_awarded }"
                :aria-label="game.trophies_awarded ? `Retirer les badges de ${game.name}` : `Distribuer les badges de ${game.name}`"
                :title="game.trophies_awarded ? 'Badges distribués — cliquer pour retirer' : 'Distribuer les badges'"
                :disabled="badgesBusy"
                @click="askBadges(game)"
              >
                <i class="ph ph-trophy" aria-hidden="true"></i>
              </button>
              <RouterLink
                :to="`/admin/games/${game.id}/edit`"
                class="btn btn-ghost btn-xs"
                :aria-label="`Éditer ${game.name}`"
                :title="`Éditer ${game.name}`"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </RouterLink>
              <DeleteButton
                :name="game.name"
                question="Supprimer définitivement cette annonce ?"
                :busy="deletion.busy.value"
                @confirm="deletion.run(game)"
              />
            </td>
          </tr>
          <tr v-if="!games.data.value.items.length">
            <td colspan="6" class="text-center text-base-content/70 py-6">Aucune annonce.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <AdminPager
      :page="games.data.value.page"
      :pages="games.data.value.pages"
      :total="games.data.value.total"
      label="Pages des annonces"
    />
  </template>
  <ModalDialog
    v-model:open="badgesOpen"
    :title="badgeGame?.trophies_awarded ? 'Retirer les badges' : 'Distribuer les badges'"
    icon="ph-trophy"
  >
    <p class="py-4 text-left whitespace-normal">
      {{
        badgeGame?.trophies_awarded
          ? `Retirer les badges distribués pour « ${badgeGame?.name} » ?`
          : `Distribuer les badges pour « ${badgeGame?.name} » ?`
      }}
    </p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="badgesOpen = false">Annuler</button>
      <button type="button" class="btn btn-primary" @click="toggleBadges">Confirmer</button>
    </div>
  </ModalDialog>
</template>
