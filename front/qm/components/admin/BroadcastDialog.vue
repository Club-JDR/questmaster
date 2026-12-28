<script setup lang="ts">
/**
 * Write to the Discord channels of the games an admin's search found, whatever
 * the page shown: all checked on opening, each can be left out. The message
 * mentions each game's GM, and the players on demand.
 */
import { computed, ref, useId, watch } from "vue";

import { apiGet, apiSend, ApiError, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";
import { useResource } from "@shared/composables/useResource";

import { actionError } from "../../gameDetails";
import { LABEL } from "@shared/forms";

type Row = Schemas["AdminGameRow"];

const PER_PAGE = 100;
/** Channels written to at once, at most (`GAME_BROADCAST_MAX`). */
const MAX_GAMES = 200;
const MAX_LENGTH = 1800;

const props = defineProps<{
  /** The list's filters, as the API's query (its page aside). */
  query: Record<string, unknown>;
  /** The message proposed. */
  template: string;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ sent: [message: string] }>();

const id = useId();
const message = ref("");
const mentionPlayers = ref(false);
const picked = ref<number[]>([]);
const error = ref("");
const { busy, run } = useAction();

const found = useResource(
  async () => {
    const rows: Row[] = [];
    let pages = 1;
    for (let page = 1; page <= Math.min(pages, MAX_GAMES / PER_PAGE); page += 1) {
      const answer = await apiGet("/admin/games/", {}, { ...props.query, page, per_page: PER_PAGE });
      rows.push(...answer.items);
      pages = answer.pages;
    }
    return { more: pages > MAX_GAMES / PER_PAGE, total: rows.length, games: rows.filter(reachable) };
  },
  { immediate: false },
);
const unreachable = computed(() => (found.data.value ? found.data.value.total - found.data.value.games.length : 0));

function reachable(game: Row): boolean {
  return !!game.channel && (game.status === "open" || game.status === "closed");
}

function pickAll(): void {
  picked.value = (found.data.value?.games ?? []).map((game) => game.id);
}
watch(found.data, pickAll);

watch(open, (value) => {
  if (!value) return;
  message.value = props.template;
  mentionPlayers.value = false;
  error.value = "";
  // Not the former search's games while these load.
  found.data.value = null;
  void found.load();
});

const channels = (count: number) => `${count} ${count > 1 ? "salons" : "salon"}`;

async function send(): Promise<void> {
  error.value = "";
  if (!message.value.trim()) {
    error.value = "Le message est vide.";
    return;
  }
  await run(
    async () => {
      const report = await apiSend("post", "/admin/games/broadcast/", {}, {
        game_ids: picked.value,
        message: message.value,
        mention_players: mentionPlayers.value,
      });
      open.value = false;
      const left = report.skipped
        ? ` Parties laissées de côté, car archivées ou sans salon entre-temps : ${report.skipped}.`
        : "";
      emit("sent", `Message en cours d'envoi dans ${channels(report.queued)}.${left}`);
    },
    (failure) => {
      error.value = wording(failure);
    },
  );
}

function wording(failure: unknown): string {
  if (failure instanceof ApiError && failure.code === "MESSAGE_TOO_LONG") {
    const overflow = typeof failure.details.overflow === "number" ? `${failure.details.overflow} ` : "";
    return `Le message est trop long de ${overflow}caractères une fois les mentions ajoutées. Rien n'a été envoyé.`;
  }
  return actionError(failure, "Le message n'a pas pu être envoyé.");
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Écrire dans les salons" icon="ph-megaphone" wide>
    <form class="mt-4 space-y-4" @submit.prevent="send">
      <div>
        <label :for="`${id}-message`" :class="LABEL">Message</label>
        <textarea
          :id="`${id}-message`"
          v-model="message"
          class="textarea textarea-bordered w-full"
          rows="4"
          required
          :maxlength="MAX_LENGTH"
          :aria-describedby="`${id}-hint`"
        ></textarea>
        <p :id="`${id}-hint`" class="text-sm text-base-content/70 mt-1">
          Posté par le bot, avec le nom de la partie et son lien. Le·a MJ est mentionné·e.
        </p>
      </div>
      <label class="flex items-center gap-2 cursor-pointer text-sm">
        <input v-model="mentionPlayers" type="checkbox" class="checkbox checkbox-sm" />
        Mentionner aussi les joueur·euses
      </label>
      <LoadStatus
        :state="found.state.value"
        :retry="found.load"
        loading="Chargement des parties…"
        failed="Impossible de charger les parties."
      />
      <template v-if="found.data.value">
        <fieldset v-if="found.data.value.games.length">
          <legend :class="LABEL">Parties ({{ picked.length }} sur {{ found.data.value.games.length }})</legend>
          <div class="flex gap-2 my-1">
            <button type="button" class="btn btn-ghost btn-xs" @click="pickAll">Tout cocher</button>
            <button type="button" class="btn btn-ghost btn-xs" @click="picked = []">Tout décocher</button>
          </div>
          <ul class="max-h-60 overflow-y-auto">
            <li v-for="game in found.data.value.games" :key="game.id">
              <label class="flex items-center gap-2 py-1 cursor-pointer text-sm">
                <input v-model="picked" type="checkbox" class="checkbox checkbox-sm" :value="game.id" />
                <span>
                  {{ game.name }}
                  <span class="text-base-content/70">{{ game.gm?.name }}</span>
                </span>
              </label>
            </li>
          </ul>
        </fieldset>
        <EmptyState v-else section text="Aucune partie ouverte ou complète avec un salon dans cette recherche." />
        <p v-if="unreachable" class="text-xs text-base-content/70">
          Non listées, car brouillons, archivées ou sans salon : {{ unreachable }}.
        </p>
        <p v-if="found.data.value.more" class="text-sm text-warning-accent">
          Seuls les {{ MAX_GAMES }} premiers résultats sont pris en compte : affinez la recherche pour les autres.
        </p>
      </template>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || !picked.length">
          {{ picked.length ? `Envoyer dans ${channels(picked.length)}` : "Envoyer" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
