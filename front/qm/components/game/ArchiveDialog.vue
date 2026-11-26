<script setup lang="ts">
/**
 * Archive a game (or delete a draft). Archiving is final: the button waits
 * ten seconds and for the GM to confirm the sessions are right, and the
 * dialog warns when they do not match the announced length. Without a session
 * no badge is handed out (the API ignores the request): the option is off.
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { archiveWarning, type GamePage } from "../../gameDetails";

const props = defineProps<{ game: GamePage; busy: boolean; error: string }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ archive: [awardTrophies: boolean]; delete: [] }>();

const WAIT_SECONDS = 10;

const draft = computed(() => props.game.status === "draft");
const count = computed(() => props.game.sessions.length);
const warning = computed(() => archiveWarning(props.game.length, count.value));
const noBadges = computed(() => count.value === 0);

const awardTrophies = ref(false);
const sessionsConfirmed = ref(false);
const remaining = ref(WAIT_SECONDS);
let timer: ReturnType<typeof setInterval> | undefined;

watch(open, (value) => {
  clearInterval(timer);
  if (!value) return;
  awardTrophies.value = false;
  sessionsConfirmed.value = false;
  remaining.value = WAIT_SECONDS;
  timer = setInterval(() => {
    remaining.value -= 1;
    if (remaining.value <= 0) clearInterval(timer);
  }, 1000);
});
onBeforeUnmount(() => clearInterval(timer));

const s = computed(() => (count.value > 1 ? "s" : ""));
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="draft ? 'Supprimer ce brouillon ?' : 'Partie terminée ?'"
    :icon="draft ? 'ph-trash' : 'ph-archive'"
    icon-class=""
  >
    <div class="py-4 space-y-3">
      <div class="alert alert-error text-sm">
        <i class="ph ph-warning" aria-hidden="true"></i>
        <span class="font-bold">Action définitive et irréversible.</span>
      </div>
      <template v-if="!draft">
        <div class="alert alert-warning text-sm">
          <i class="ph ph-info" aria-hidden="true"></i>
          <span>Le salon et le rôle seront supprimés. En cas de doute, utilisez « Signaler ».</span>
        </div>
        <label
          class="flex items-center gap-3 p-2 rounded-lg"
          :class="noBadges ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-base-200'"
        >
          <input
            v-model="awardTrophies"
            class="toggle toggle-primary"
            type="checkbox"
            :disabled="noBadges"
            :aria-describedby="noBadges ? 'no-badges' : undefined"
          />
          <span class="text-sm">Distribuer les badges</span>
        </label>
        <div v-if="noBadges" id="no-badges" class="alert alert-warning py-1.5 px-2 text-xs">
          <i class="ph ph-warning" aria-hidden="true"></i>
          <span>
            Aucune session renseignée : aucun badge ne sera distribué. Ajoutez les sessions jouées
            avant d'archiver.
          </span>
        </div>
        <div class="rounded-lg border border-base-200 p-2 space-y-1.5">
          <p class="text-xs text-base-content/70 px-1">
            {{ count }} session{{ s }} renseignée{{ s }}.
          </p>
          <div v-if="warning" class="alert alert-warning py-1.5 px-2 text-xs">
            <i class="ph ph-warning" aria-hidden="true"></i>
            <span>{{ warning }}</span>
          </div>
          <label class="flex items-center gap-3 cursor-pointer rounded-lg hover:bg-base-200 p-1">
            <input v-model="sessionsConfirmed" class="toggle toggle-primary" type="checkbox" />
            <span class="text-sm">Je confirme que les sessions sont correctes</span>
          </label>
        </div>
      </template>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
    </div>
    <div class="modal-action">
      <button type="button" class="btn" @click="open = false">Annuler</button>
      <button
        v-if="draft"
        type="button"
        class="btn btn-error"
        :disabled="busy"
        @click="emit('delete')"
      >
        Supprimer
      </button>
      <button
        v-else
        id="archiveBtn"
        type="button"
        class="btn btn-error"
        :disabled="busy || remaining > 0 || !sessionsConfirmed"
        @click="emit('archive', awardTrophies)"
      >
        Archiver<template v-if="remaining > 0"> ({{ remaining }})</template>
      </button>
    </div>
  </ModalDialog>
</template>
