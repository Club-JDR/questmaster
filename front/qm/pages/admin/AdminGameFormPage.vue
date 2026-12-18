<script setup lang="ts">
/**
 * The raw editor of a game (`/admin/games/<id>/edit`, admins only): every
 * column as stored, slug, status and Discord ids included, written as is (no
 * Discord sync); the roster corrected (archived games too: record only) and
 * spectators removed.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, apiSend, type Schemas } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonField from "@shared/components/SkeletonField.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import SearchableSelect from "@shared/components/SearchableSelect.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import {
  ADMIN_GAME_ERRORS,
  adminGameBody,
  AMBIENCES,
  CHARACTERS,
  CLASSIFICATION,
  FREQUENCIES,
  GAME_STATUSES,
  GAME_TYPES,
  RESTRICTIONS,
  ROSTER_ERRORS,
  toAdminGameForm,
  XP_LEVELS,
  type AdminGame,
  type AdminGameForm,
} from "../../admin/adminGames";
import { adminError, type ActionStatus } from "../../admin/lists";
import AdminActionStatus from "../../components/admin/AdminActionStatus.vue";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { flashOnNextPage } from "../../flash";
import { actionError } from "../../gameDetails";
import { useUnsavedGuard } from "../../unsaved";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const OPTIONAL = "font-normal text-xs text-base-content/70";
const CARD = "card bg-base-100 shadow-md";
const LIST = "/admin/games/";

const route = useRoute();
const router = useRouter();
const gameId = computed(() => Number(route.params.id));

const page = useResource(async () => {
  const [game, systems, vtts, events] = await Promise.all([
    apiGet("/admin/games/{gameId}/", { gameId: gameId.value }),
    apiGet("/systems/"),
    apiGet("/vtts/"),
    apiGet("/special-events/"),
  ]);
  return { game, systems, vtts, events };
});
const systemOptions = computed(() =>
  (page.data.value?.systems ?? []).map((system) => ({ value: String(system.id), label: system.name })),
);
const game = ref<AdminGame | null>(null);
const form = ref<AdminGameForm | null>(null);
const { saved: markSaved } = useUnsavedGuard(() => form.value);
watch(page.data, (loaded) => {
  if (!loaded) return;
  game.value = loaded.game;
  form.value = toAdminGameForm(loaded.game);
  markSaved();
});

// ── The GM: a member picked by name, or a typed Discord id ──
const gmPicker = ref<InstanceType<typeof UserTypeahead> | null>(null);
const gmChanging = ref(false);
const gmLabel = computed(() => {
  const gm = game.value?.gm;
  return gm ? `${gm.name} (${gm.username || gm.id})` : (form.value?.gmId ?? "");
});

// ── Save ──
const { busy, run } = useAction();
const error = ref<string | null>(null);
async function submit(): Promise<void> {
  const data = form.value;
  if (!data || busy.value) return;
  if (gmChanging.value) {
    const picked = gmPicker.value?.resolve();
    if (!picked) return;
    data.gmId = picked;
  }
  await run(
    async () => {
      error.value = null;
      await apiSend("patch", "/admin/games/{gameId}/", { gameId: gameId.value }, adminGameBody(data));
      markSaved();
      flashOnNextPage({ category: "success", message: "Annonce mise à jour." });
      await router.push(LIST);
    },
    (failure) => {
      error.value = adminError(failure, ADMIN_GAME_ERRORS, "Les informations saisies sont invalides.");
    },
  );
}

// ── Roster (applied at once, apart from the form) ──
const rosterStatus = ref<ActionStatus | null>(null);
const { busy: rosterBusy, run: runRoster } = useAction();
const playerPicker = ref<InstanceType<typeof UserTypeahead> | null>(null);

async function roster(action: () => Promise<unknown>, done: string): Promise<void> {
  await runRoster(
    async () => {
      rosterStatus.value = null;
      const updated = await action();
      if (updated && typeof updated === "object" && "viewers" in updated) game.value = updated as AdminGame;
      else game.value = await apiGet("/admin/games/{gameId}/", { gameId: gameId.value });
      rosterStatus.value = { ok: true, message: done };
    },
    (failure) => {
      rosterStatus.value = { ok: false, message: actionError(failure, "La modification a échoué.", ROSTER_ERRORS) };
      if (failure instanceof ApiError && failure.code === "NOT_FOUND")
        rosterStatus.value.message = "Annonce introuvable.";
    },
  );
}

function addPlayer(): void {
  const userId = playerPicker.value?.resolve();
  if (!userId) return;
  void roster(
    () => apiSend("put", "/admin/games/{gameId}/players/{userId}/", { gameId: gameId.value, userId }),
    "Joueur·euse ajouté·e.",
  );
}

// One confirmation dialog for both removals.
type Removal = { kind: "player" | "viewer"; user: Schemas["PublicUser"] | Schemas["User"] };
const removal = ref<Removal | null>(null);
const removalOpen = ref(false);
function askRemoval(next: Removal): void {
  removal.value = next;
  removalOpen.value = true;
}
function confirmRemoval(): void {
  const next = removal.value;
  removalOpen.value = false;
  if (!next) return;
  const params = { gameId: gameId.value, userId: next.user.id };
  void (next.kind === "player"
    ? roster(() => apiSend("delete", "/admin/games/{gameId}/players/{userId}/", params), "Joueur·euse retiré·e.")
    : roster(() => apiSend("delete", "/admin/games/{gameId}/viewers/{userId}/", params), "Spectateur·ice retiré·e."));
}
const removalQuestion = computed(() => {
  const next = removal.value;
  if (!next) return "";
  return next.kind === "player"
    ? `Retirer ${next.user.name} de la partie ?`
    : `Retirer ${next.user.name} des spectateur·ices ?`;
});
</script>

<template>
  <AdminPageHeader title="Éditer l'annonce" icon="ph-note-pencil" />
  <LoadStatus :state="page.state.value" :retry="page.load" not-found="Annonce introuvable." failed="Impossible de charger l'annonce.">
    <!-- The form's cards of two-column fields (identity, schedule, party, tone, texts, Discord), then the footer. -->
    <template v-if="!page.data.value" #skeleton>
      <div class="space-y-4">
        <div v-for="count in [6, 6]" :key="count" class="card bg-base-100 shadow-md">
          <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
            <SkeletonField v-for="index in count" :key="index" />
          </div>
        </div>
        <div class="card bg-base-100 shadow-md">
          <div class="card-body p-4 space-y-4">
            <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
              <SkeletonField />
              <div class="space-y-2 self-center">
                <SkeletonField shape="toggle" />
                <SkeletonField shape="toggle" />
              </div>
            </div>
            <div class="skeleton h-32 w-full"></div>
          </div>
        </div>
        <div class="card bg-base-100 shadow-md">
          <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
            <SkeletonField v-for="index in 4" :key="index" />
          </div>
        </div>
        <div class="card bg-base-100 shadow-md">
          <div class="card-body p-4 space-y-3">
            <SkeletonField shape="editor" />
            <SkeletonField />
          </div>
        </div>
        <div class="card bg-base-100 shadow-md">
          <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
            <SkeletonField v-for="index in 4" :key="index" />
          </div>
        </div>
        <div></div>
        <div class="flex justify-end gap-2 pt-2">
          <div class="skeleton h-10 w-20"></div>
          <div class="skeleton h-10 w-28"></div>
        </div>
      </div>
    </template>
  </LoadStatus>
  <form v-if="form && game && page.data.value" id="admin-game-form" class="space-y-4" @submit.prevent="submit">
    <div :class="CARD">
      <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1">
          <label for="name" :class="LABEL">Nom</label>
          <input id="name" v-model="form.name" type="text" class="input input-bordered w-full" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="slug" :class="LABEL">Slug</label>
          <input
            id="slug"
            v-model="form.slug"
            type="text"
            class="input input-bordered w-full font-mono"
            pattern="[a-z0-9]+(-[a-z0-9]+)*"
            required
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="type" :class="LABEL">Type</label>
          <select id="type" v-model="form.type" class="select select-bordered w-full" required>
            <option v-for="value in GAME_TYPES" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="status" :class="LABEL">Statut</label>
          <select id="status" v-model="form.status" class="select select-bordered w-full" required>
            <option v-for="value in GAME_STATUSES" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <template v-if="gmChanging">
            <span :class="LABEL">MJ</span>
            <UserTypeahead
              ref="gmPicker"
              input-id="gm_search"
              label="MJ : nom d'utilisateur·rice ou ID Discord"
              placeholder="Nom d'utilisateur·rice ou ID Discord"
            />
          </template>
          <template v-else>
            <label for="gm_current" :class="LABEL">MJ</label>
            <div class="flex gap-2">
              <input id="gm_current" type="text" class="input input-bordered w-full" :value="gmLabel" readonly />
              <button type="button" class="btn btn-outline" @click="gmChanging = true">Changer</button>
            </div>
          </template>
        </div>
        <div class="flex flex-col gap-1">
          <label for="special_event_id" :class="LABEL">Événement <span :class="OPTIONAL">(optionnel)</span></label>
          <select id="special_event_id" v-model="form.specialEventId" class="select select-bordered w-full">
            <option value=""></option>
            <option v-for="event in page.data.value.events" :key="event.id" :value="event.id">{{ event.name }}</option>
          </select>
        </div>
      </div>
    </div>

    <div :class="CARD">
      <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1">
          <label for="system_id" :class="LABEL">Système</label>
          <SearchableSelect
            :model-value="String(form.systemId)"
            input-id="system_id"
            :options="systemOptions"
            required
            placeholder="Rechercher un système…"
            no-match="Aucun système à ce nom"
            invalid-message="Choisissez un système dans la liste."
            @update:model-value="form.systemId = $event ? Number($event) : ''"
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="vtt_id" :class="LABEL">VTT <span :class="OPTIONAL">(optionnel)</span></label>
          <select id="vtt_id" v-model="form.vttId" class="select select-bordered w-full">
            <option value=""></option>
            <option v-for="vtt in page.data.value.vtts" :key="vtt.id" :value="vtt.id">{{ vtt.name }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="length" :class="LABEL">Durée (texte)</label>
          <input id="length" v-model="form.length" type="text" class="input input-bordered w-full" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="session_length" :class="LABEL">Durée d'une session (h)</label>
          <input
            id="session_length"
            v-model.number="form.sessionLength"
            type="number"
            step="0.5"
            min="0.5"
            max="24"
            class="input input-bordered w-full"
            required
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="date" :class="LABEL">Date</label>
          <input id="date" v-model="form.date" type="datetime-local" class="input input-bordered w-full" required />
        </div>
        <div class="flex flex-col gap-1">
          <label for="frequency" :class="LABEL">Fréquence <span :class="OPTIONAL">(optionnel)</span></label>
          <select id="frequency" v-model="form.frequency" class="select select-bordered w-full">
            <option value=""></option>
            <option v-for="value in FREQUENCIES" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
      </div>
    </div>

    <div :class="CARD">
      <div class="card-body p-4 space-y-4">
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div class="flex flex-col gap-1">
            <label for="party_size" :class="LABEL">Nombre de joueur·euses</label>
            <input
              id="party_size"
              v-model.number="form.partySize"
              type="number"
              min="1"
              max="99"
              class="input input-bordered w-full"
              required
            />
          </div>
          <div class="flex flex-col gap-2 md:mt-7">
            <label class="flex items-center gap-2 cursor-pointer select-none">
              <input v-model="form.partySelection" type="checkbox" class="toggle toggle-primary toggle-sm" />
              <span class="text-sm text-base-content/70">Sur sélection</span>
            </label>
            <label class="flex items-center gap-2 cursor-pointer select-none">
              <input v-model="form.openToViewers" type="checkbox" class="toggle toggle-primary toggle-sm" />
              <span class="text-sm text-base-content/70">Ouverte aux spectateur·ices</span>
            </label>
          </div>
          <div v-if="form.partySelection" class="flex flex-col gap-1">
            <label for="candidate_limit" :class="LABEL">Candidatures max. (facultatif)</label>
            <input
              id="candidate_limit"
              v-model.number="form.candidateLimit"
              type="number"
              :min="form.partySize || 1"
              max="99"
              class="input input-bordered w-full"
            />
          </div>
        </div>

        <section class="border-t border-base-200 pt-4" aria-labelledby="roster-heading">
          <h2 id="roster-heading" class="sr-only">Participants</h2>
          <p class="text-xs text-base-content/70 mb-2">Appliqué tout de suite, sans enregistrer le reste du formulaire.</p>
          <AdminActionStatus :status="rosterStatus" />
          <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <h3 :class="LABEL" class="mb-2">Joueur·euses ({{ game.players?.length ?? 0 }})</h3>
              <ul v-if="game.players?.length" class="space-y-1">
                <li
                  v-for="player in game.players"
                  :key="player.id"
                  class="flex items-center justify-between gap-2 text-sm"
                >
                  <span class="truncate"
                    >{{ player.name }} <span class="text-base-content/70 font-mono text-xs">({{ player.id }})</span></span
                  >
                  <button
                    type="button"
                    class="btn btn-ghost btn-xs text-error-accent"
                    :aria-label="`Retirer ${player.name} de la partie`"
                    :disabled="rosterBusy"
                    @click="askRemoval({ kind: 'player', user: player })"
                  >
                    <i class="ph ph-x" aria-hidden="true"></i>
                  </button>
                </li>
              </ul>
              <p v-else class="text-sm text-base-content/70">Aucun·e joueur·euse inscrit·e.</p>
              <div class="flex items-start gap-2 mt-3">
                <UserTypeahead
                  ref="playerPicker"
                  input-id="add_player"
                  label="Joueur·euse à ajouter (nom ou ID Discord)"
                  placeholder="Nom ou ID Discord"
                />
                <button type="button" class="btn btn-primary gap-1" :disabled="rosterBusy" @click="addPlayer">
                  <i class="ph ph-user-plus" aria-hidden="true"></i> Ajouter
                </button>
              </div>
            </div>
            <div>
              <h3 :class="LABEL" class="mb-2">Spectateur·ices ({{ game.viewers.length }})</h3>
              <ul v-if="game.viewers.length" class="space-y-1">
                <li
                  v-for="viewer in game.viewers"
                  :key="viewer.id"
                  class="flex items-center justify-between gap-2 text-sm"
                >
                  <span class="truncate"
                    >{{ viewer.name }} <span class="text-base-content/70 font-mono text-xs">({{ viewer.id }})</span></span
                  >
                  <button
                    type="button"
                    class="btn btn-ghost btn-xs text-error-accent"
                    :aria-label="`Retirer ${viewer.name} des spectateur·ices`"
                    :disabled="rosterBusy"
                    @click="askRemoval({ kind: 'viewer', user: viewer })"
                  >
                    <i class="ph ph-x" aria-hidden="true"></i>
                  </button>
                </li>
              </ul>
              <p v-else class="text-sm text-base-content/70">Aucun·e spectateur·ice.</p>
            </div>
          </div>
        </section>
      </div>
    </div>

    <div :class="CARD">
      <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1">
          <label for="xp" :class="LABEL">Expérience</label>
          <select id="xp" v-model="form.xp" class="select select-bordered w-full">
            <option v-for="value in XP_LEVELS" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="characters" :class="LABEL">Personnages</label>
          <select id="characters" v-model="form.characters" class="select select-bordered w-full">
            <option value=""></option>
            <option v-for="value in CHARACTERS" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="restriction" :class="LABEL">Avertissement</label>
          <select id="restriction" v-model="form.restriction" class="select select-bordered w-full" required>
            <option v-for="value in RESTRICTIONS" :key="value" :value="value">{{ value }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="restriction_tags" :class="LABEL">Thèmes <span :class="OPTIONAL">(séparés par des virgules)</span></label>
          <input id="restriction_tags" v-model="form.restrictionTags" type="text" class="input input-bordered w-full" />
        </div>
      </div>
    </div>

    <div :class="CARD">
      <div class="card-body p-4 space-y-3">
        <div class="flex flex-col gap-1">
          <label for="description" :class="LABEL">Description</label>
          <textarea id="description" v-model="form.description" rows="6" class="textarea textarea-bordered w-full" required></textarea>
        </div>
        <div class="flex flex-col gap-1">
          <label for="complement" :class="LABEL">Informations complémentaires <span :class="OPTIONAL">(optionnel)</span></label>
          <textarea id="complement" v-model="form.complement" rows="2" class="textarea textarea-bordered w-full"></textarea>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <fieldset>
            <legend :class="LABEL">Classification (0–2)</legend>
            <div class="space-y-2 mt-1">
              <div v-for="axis in CLASSIFICATION" :key="axis.key">
                <label :for="`class-${axis.key}`" class="text-xs text-base-content/70 block mb-0.5">{{ axis.label }}</label>
                <input
                  :id="`class-${axis.key}`"
                  v-model.number="form.classification[axis.key]"
                  type="range"
                  class="range range-primary range-xs w-full"
                  min="0"
                  max="2"
                  step="1"
                />
              </div>
            </div>
          </fieldset>
          <fieldset>
            <legend :class="LABEL">Ambiance</legend>
            <div class="space-y-2 mt-1">
              <label v-for="mood in AMBIENCES" :key="mood.key" class="flex items-center gap-2 cursor-pointer select-none">
                <input v-model="form.ambience" type="checkbox" class="toggle toggle-primary toggle-sm" :value="mood.key" />
                <span class="text-sm">{{ mood.label }}</span>
              </label>
            </div>
          </fieldset>
        </div>
      </div>
    </div>

    <div :class="CARD">
      <div class="card-body p-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1 md:col-span-2">
          <label for="img" :class="LABEL">Image (URL)</label>
          <input id="img" v-model="form.img" type="url" class="input input-bordered w-full" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="channel" :class="LABEL">Channel ID</label>
          <input id="channel" v-model="form.channel" type="text" class="input input-bordered w-full font-mono" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="msg_id" :class="LABEL">Message ID</label>
          <input id="msg_id" v-model="form.msgId" type="text" class="input input-bordered w-full font-mono" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="role" :class="LABEL">Role ID</label>
          <input id="role" v-model="form.role" type="text" class="input input-bordered w-full font-mono" />
        </div>
      </div>
    </div>

    <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
  </form>
  <ModalDialog v-model:open="removalOpen" title="Retirer un participant" icon="ph-user-minus" icon-class="text-error">
    <p class="py-4 text-left whitespace-normal">{{ removalQuestion }}</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="removalOpen = false">Annuler</button>
      <button type="button" class="btn btn-error" @click="confirmRemoval">Retirer</button>
    </div>
  </ModalDialog>
</template>
