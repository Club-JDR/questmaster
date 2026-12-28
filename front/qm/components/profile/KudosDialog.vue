<script setup lang="ts">
/**
 * Leave a member a thumbs-up for a game played together, with an optional
 * message; or rewrite the message of one already left (its game stays).
 */
import { computed, defineAsyncComponent, ref, watch } from "vue";

import { apiSend, type Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { useAction } from "@shared/composables/useAction";

import { KUDOS_MESSAGE_MAX, kudosError } from "../../members";
import { LABEL } from "@shared/forms";

// EasyMDE stays out of the profile's chunk: loaded when the dialog opens.
const MarkdownEditor = defineAsyncComponent(() => import("../forms/MarkdownEditor.vue"));

const props = defineProps<{
  memberId: string;
  name: string;
  /** The games not thanked for yet (a new thumbs-up). */
  games: Schemas["GameRef"][];
  /** The thumbs-up rewritten, or null for a new one. */
  editing: Schemas["Kudos"] | null;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ saved: [message: string] }>();

const gameId = ref<number | null>(null);
const message = ref("");
const failure = ref("");

watch(open, (value) => {
  if (!value) return;
  failure.value = "";
  message.value = props.editing?.message ?? "";
  gameId.value = props.editing?.game?.id ?? props.games[0]?.id ?? null;
});

const count = computed(() => `${message.value.length} / ${KUDOS_MESSAGE_MAX}`);
const title = computed(() =>
  props.editing ? "Modifier mon pouce" : `Laisser un pouce à ${props.name}`,
);

const { busy, run } = useAction();

async function submit(): Promise<void> {
  failure.value = "";
  const text = message.value.trim() || null;
  await run(
    async () => {
      if (props.editing) {
        await apiSend("patch", "/kudos/{kudosId}/", { kudosId: props.editing.id }, { message: text });
        emit("saved", "Pouce modifié.");
      } else {
        if (gameId.value === null) return;
        await apiSend("post", "/users/{userId}/kudos/", { userId: props.memberId }, { game_id: gameId.value, message: text });
        emit("saved", `Pouce envoyé à ${props.name}. Merci !`);
      }
      open.value = false;
    },
    (error) => {
      failure.value = kudosError(error, "Impossible d'envoyer ce pouce. Réessayez.");
    },
  );
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" icon="ph-thumbs-up">
    <form class="py-3 space-y-4" @submit.prevent="submit">
      <label v-if="!editing" class="form-control w-full">
        <span :class="LABEL">Pour quelle partie ?</span>
        <select v-model="gameId" class="select select-bordered w-full" required aria-describedby="kudos-game-help">
          <option v-for="game in games" :key="game.id" :value="game.id">{{ game.name }}</option>
        </select>
        <span id="kudos-game-help" class="text-xs text-base-content/70 mt-1">
          Les parties où vous avez partagé une session. Un pouce par partie.
        </span>
      </label>
      <p v-else class="text-sm">
        Pour <strong>{{ editing.game?.name ?? "une partie supprimée" }}</strong>
      </p>
      <div class="form-control w-full">
        <span id="kudos-message-label" :class="LABEL">
          Message <span class="font-normal text-base-content/70">(facultatif)</span>
        </span>
        <MarkdownEditor
          v-if="open"
          v-model="message"
          label-id="kudos-message-label"
          min-height="120px"
          placeholder="Une scène, un moment, un merci…"
          gifs
        />
        <span class="flex justify-between gap-3 mt-1 text-xs text-base-content/70">
          <span id="kudos-message-help">
            Lu seulement par {{ name }} (et les modérateurs). Mise en forme et GIF Giphy ou Tenor (bouton GIF : collez
            le lien de l'image).
            <template v-if="editing">Le message d'origine reste conservé pour la modération.</template>
          </span>
          <span
            id="kudos-message-count"
            class="shrink-0"
            :class="{ 'text-error-accent': message.length > KUDOS_MESSAGE_MAX }"
            >{{ count }}</span
          >
        </span>
      </div>
      <p v-if="failure" role="alert" class="text-sm text-error-accent">{{ failure }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || (!editing && gameId === null)">
          {{ editing ? "Enregistrer" : "Envoyer le pouce" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
