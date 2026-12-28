<script setup lang="ts">
/**
 * Shown once, right after "One-shot ponctuel" created this game: the GM picks
 * which of the campaign's players join this table (all checked to start with).
 */
import { ref, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import PlayerPicker from "./PlayerPicker.vue";

const props = defineProps<{ players: Schemas["PublicUser"][]; busy: boolean; error: string }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ confirm: [ids: string[]] }>();

const kept = ref<string[]>(props.players.map((player) => player.id));
watch(
  () => props.players,
  (players) => (kept.value = players.map((player) => player.id)),
);
</script>

<template>
  <ModalDialog v-model:open="open" title="Reporter les joueur·euses" icon="ph-users" wide>
    <template v-if="players.length">
      <p class="text-sm text-base-content/70 mt-2 mb-4">
        Le one-shot a été créé. Choisissez qui, parmi les joueur·euses actuel·les de la campagne,
        rejoint cette table.
      </p>
      <PlayerPicker v-model="kept" :players="players" id-prefix="branch" />
    </template>
    <p v-else class="text-center py-4 text-base-content/70">
      La campagne n'a aucun·e joueur·euse à reporter pour l'instant.
    </p>
    <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="open = false">
        {{ players.length ? "Passer" : "Fermer" }}
      </button>
      <button
        v-if="players.length"
        type="button"
        class="btn btn-primary gap-1"
        :disabled="busy"
        @click="emit('confirm', kept)"
      >
        <i class="ph ph-check-circle" aria-hidden="true"></i> Confirmer
      </button>
    </div>
  </ModalDialog>
</template>
