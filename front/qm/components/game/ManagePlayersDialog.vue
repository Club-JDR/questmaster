<script setup lang="ts">
/**
 * The GM manages the roster: uncheck players to remove them, or add a member
 * by name or Discord ID. Only the players shown when the dialog opened can be
 * removed, so someone registering meanwhile is never dropped.
 */
import { computed, ref, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import UserTypeahead from "@shared/components/UserTypeahead.vue";

import PlayerPicker from "./PlayerPicker.vue";

const props = defineProps<{ players: Schemas["PublicUser"][]; busy: boolean; error: string }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ remove: [ids: string[]]; add: [id: string] }>();

const tab = ref<"roster" | "add">("roster");
const shown = ref<Schemas["PublicUser"][]>([]);
const kept = ref<string[]>([]);
const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);

watch(open, (value) => {
  if (!value) return;
  tab.value = "roster";
  shown.value = [...props.players];
  kept.value = props.players.map((player) => player.id);
});
// After a change the dialog shows the current roster.
watch(
  () => props.players,
  (players) => {
    if (!open.value) return;
    shown.value = [...players];
    kept.value = players.map((player) => player.id);
  },
);

const removed = computed(() =>
  shown.value.filter((player) => !kept.value.includes(player.id)).map((player) => player.id),
);

function submitAdd(): void {
  const id = typeahead.value?.resolve();
  if (id) emit("add", id);
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Gérer les joueur·euses" icon="ph-users" wide>
    <div role="tablist" class="tabs tabs-lift mt-4" aria-label="Gestion des joueur·euses">
      <button
        id="tab-roster"
        type="button"
        role="tab"
        class="tab"
        :class="tab === 'roster' ? 'tab-active' : 'text-base-content/70'"
        :aria-selected="tab === 'roster'"
        aria-controls="panel-roster"
        @click="tab = 'roster'"
      >
        Inscriptions
      </button>
      <button
        id="tab-add"
        type="button"
        role="tab"
        class="tab"
        :class="tab === 'add' ? 'tab-active' : 'text-base-content/70'"
        :aria-selected="tab === 'add'"
        aria-controls="panel-add"
        @click="tab = 'add'"
      >
        Ajouter
      </button>
    </div>

    <div v-show="tab === 'roster'" id="panel-roster" role="tabpanel" aria-labelledby="tab-roster" class="py-4">
      <template v-if="shown.length">
        <p class="text-sm text-base-content/70 mb-4">Décochez pour désinscrire, puis confirmez.</p>
        <PlayerPicker v-model="kept" :players="shown" id-prefix="manage" />
        <button
          type="button"
          class="btn btn-primary btn-block"
          :disabled="busy || removed.length === 0"
          @click="emit('remove', removed)"
        >
          <i class="ph ph-check-circle" aria-hidden="true"></i> Confirmer
        </button>
      </template>
      <p v-else class="text-center py-4 text-base-content/70">Aucun·e joueur·euse</p>
    </div>

    <div v-show="tab === 'add'" id="panel-add" role="tabpanel" aria-labelledby="tab-add" class="py-4">
      <p class="text-sm text-base-content/70 mb-4">
        Recherchez par nom d'utilisateur·rice, ou collez un
        <a
          href="https://support.discord.com/hc/fr/articles/206346498"
          target="_blank"
          rel="noopener noreferrer"
          class="link link-primary"
          >ID Discord<span class="sr-only"> (nouvel onglet)</span></a
        >.
      </p>
      <form class="flex gap-2 items-start" @submit.prevent="submitAdd">
        <UserTypeahead
          ref="typeahead"
          input-id="add-player"
          label="Rechercher un·e joueur·euse"
          placeholder="Nom d'utilisateur·rice ou ID Discord"
        />
        <button type="submit" class="btn btn-primary gap-1" :disabled="busy">
          <i class="ph ph-user-plus" aria-hidden="true"></i> Ajouter
        </button>
      </form>
    </div>

    <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
    <div class="modal-action">
      <button type="button" class="btn" @click="open = false">Fermer</button>
    </div>
  </ModalDialog>
</template>
