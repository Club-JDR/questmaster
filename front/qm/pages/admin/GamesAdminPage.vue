<script setup lang="ts">
/**
 * Every game, drafts included (`/admin/games/`, admins only), newest first,
 * searched (name, status, type, public, system, VTT, GM, badges awarded, days
 * without a session or paused) and
 * paginated by the API: the raw editor, an archived game's
 * badges awarded or taken back, a draft's deletion (database only), and a
 * message to the Discord channels of the games found.
 * Its guided tour: its button, `?visite=1` and the help centre.
 */
import { computed, ref, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import PageTour from "@shared/components/PageTour.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";
import { formatDate, toParisInput } from "@shared/format";
import type { SearchField, SearchSchema } from "@shared/search/query";

import { GAME_STATUS_LABELS, GAME_TYPE_LABELS, TROPHY_ERRORS } from "../../admin/adminGames";
import { ADMIN_PAGE_SIZE, useDeletion, type ActionStatus } from "../../admin/lists";
import { boundsParams, compactQuery, flagParam, pickedOf, useAdminSearch, valueParam, yesNoField } from "../../admin/search";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminPager from "../../components/admin/AdminPager.vue";
import AdminSearchBar from "../../components/admin/AdminSearchBar.vue";
import BroadcastDialog from "../../components/admin/BroadcastDialog.vue";
import DeleteButton from "../../components/admin/DeleteButton.vue";
import { actionError } from "../../gameDetails";
import { gameSearchSchema } from "../../games";
import { ADMIN_GAMES_TOUR } from "../../tours";

type Row = Schemas["AdminGameRow"];

// ── Search: the name, and the game lists' filters plus `badges:` ──
const systems = useResource(() => apiGet("/systems/"));
const vtts = useResource(() => apiGet("/vtts/"));
const FIELDS = new Set(["statut", "type", "public", "système", "vtt", "mj"]);
const DAYS: SearchField[] = [
  {
    key: "inactive",
    aliases: ["sommeil", "inactif"],
    description: "Jours sans session, annonce ouverte ou complète, hors pause (>60 : plus de 60)",
    kind: "number",
  },
  { key: "pause", aliases: ["enpause"], description: "Jours depuis la mise en pause (>90 : plus de 90)", kind: "number" },
];
const schema = computed<SearchSchema>(() => {
  const choices = { systems: systems.data.value ?? [], vtts: vtts.data.value ?? [], gms: [] };
  return {
    text: "le nom et le slug de l'annonce",
    fields: [
      ...gameSearchSchema(choices, { drafts: true }).fields.filter((field) => FIELDS.has(field.key)),
      yesNoField("badges", "Badges distribués (une annonce archivée)", ["badge", "trophees"]),
      ...DAYS,
    ],
  };
});
const QUICK = [
  { label: "Brouillons", query: "statut:brouillon" },
  { label: "Archivées sans badges", query: "statut:archivée badges:non" },
  { label: "Campagnes en cours", query: "type:campagne statut:ouverte,complète" },
  { label: "Sans session depuis 2 mois", query: "inactive:>60", title: "Ni session passée récente, ni session prévue, et pas en pause" },
  { label: "En pause depuis 3 mois", query: "pause:>90", title: "Des campagnes peut-être oubliées" },
];
const { page, parsed } = useAdminSearch(() => schema.value);
const query = computed(() => {
  const asked = parsed.value;
  return {
    page: page.value,
    per_page: ADMIN_PAGE_SIZE,
    search: asked.text || undefined,
    status: pickedOf(asked, "statut"),
    type: pickedOf(asked, "type"),
    restriction: pickedOf(asked, "public"),
    system_id: valueParam(asked, "système"),
    vtt_id: valueParam(asked, "vtt"),
    gm: valueParam(asked, "mj"),
    trophies: flagParam(asked, "badges"),
    ...boundsParams(asked, "inactive", ["idle_min", "idle_max"]),
    ...boundsParams(asked, "pause", ["paused_min", "paused_max"]),
  };
});
const games = useResource(() => apiGet("/admin/games/", {}, compactQuery(query.value)), { immediate: false });
// A system or a VTT is named, so the list waits for them (else it would load unfiltered first).
const choicesLoaded = computed(() => systems.state.value !== "loading" && vtts.state.value !== "loading");
watch(
  [choicesLoaded, () => JSON.stringify(query.value)],
  ([loaded]) => {
    if (loaded) void games.load();
  },
  { immediate: true },
);

const outcome = ref<ActionStatus | null>(null);
const deletion = useDeletion(
  (game: Row) => apiSend("delete", "/games/{slug}/", { slug: game.slug }),
  games.refresh,
  {
    done: "Annonce supprimée.",
    // The row was still a draft when the list loaded, not any more.
    byCode: { INVALID_STATUS: "Seul un brouillon peut être supprimé : une annonce publiée s'archive." },
  },
);
watch(deletion.status, (status) => {
  if (status) outcome.value = status;
});

// ── A message to the channels of the games found ──
const broadcastOpen = ref(false);
const broadcastQuery = computed(() => ({ ...compactQuery(query.value), page: undefined, per_page: undefined }));
const broadcastTemplate = computed(() => {
  const asked = query.value;
  if ("paused_min" in asked) {
    return "Cette campagne est en pause depuis un moment. Est-elle toujours d'actualité ? Reprenez-la avec /reprendre, ou archivez-la sur QuestMaster si elle est terminée.";
  }
  if ("idle_min" in asked) {
    return "Cette partie n'a pas eu de session depuis un moment. Pensez à ajouter vos sessions sur QuestMaster, à mettre la campagne en pause avec /pause, ou à archiver la partie si elle est terminée.";
  }
  return "";
});
function onBroadcast(message: string): void {
  outcome.value = { ok: true, message };
}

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
  <PageTour :steps="ADMIN_GAMES_TOUR" :ready="!!games.data.value" />
  <AdminPageHeader title="Annonces" icon="ph-scroll" />
  <AdminSearchBar data-tour="admin-games-search" placeholder="Nom, slug… ou statut:archivée badges:non mj:…" :schema="schema" :quick="QUICK" />
  <AdminActionStatus :status="outcome" />
  <div v-if="games.data.value?.items.length" class="flex justify-end mb-3">
    <button type="button" data-tour="admin-games-broadcast" class="btn btn-sm btn-outline" @click="broadcastOpen = true">
      <i class="ph ph-megaphone" aria-hidden="true"></i> Écrire dans les salons
    </button>
  </div>
  <LoadStatus :state="games.state.value" :retry="games.load" loading="Chargement des annonces…" failed="Impossible de charger les annonces.">
    <!-- A game per row: its name, its slug under it. -->
    <template v-if="!games.data.value" #skeleton>
      <SkeletonTable two-line :rows="10" :columns="7" />
    </template>
  </LoadStatus>
  <template v-if="games.data.value">
    <div data-tour="admin-games-list" class="card bg-base-100 overflow-x-auto">
      <table class="table table-zebra">
        <thead>
          <tr>
            <th scope="col">Nom</th>
            <th scope="col">MJ</th>
            <th scope="col">Type</th>
            <th scope="col">Date</th>
            <th scope="col">Dernière session</th>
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
            <td><span class="badge badge-outline badge-sm">{{ GAME_TYPE_LABELS[game.type] }}</span></td>
            <td class="whitespace-nowrap text-sm">{{ when(game) }}</td>
            <td class="whitespace-nowrap text-sm">{{ game.last_session_at ? formatDate(game.last_session_at, "short") : "—" }}</td>
            <td>
              <span class="badge badge-sm">{{ GAME_STATUS_LABELS[game.status] }}</span>
              <span v-if="game.paused_at" class="text-xs text-base-content/70 block whitespace-nowrap">
                en pause depuis le {{ formatDate(game.paused_at, "short") }}
              </span>
            </td>
            <td class="text-right whitespace-nowrap">
              <button
                v-if="game.status === 'archived'"
                type="button"
                data-tour="admin-games-badges"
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
              <!-- The API deletes only a draft: a published game is archived instead. -->
              <DeleteButton
                v-if="game.status === 'draft'"
                :name="game.name"
                question="Supprimer définitivement cette annonce ?"
                :busy="deletion.busy.value"
                @confirm="deletion.run(game)"
              />
            </td>
          </tr>
          <tr v-if="!games.data.value.items.length">
            <td colspan="7"><EmptyState text="Aucune annonce." /></td>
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
  <BroadcastDialog
    v-model:open="broadcastOpen"
    :query="broadcastQuery"
    :template="broadcastTemplate"
    @sent="onBroadcast"
  />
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
