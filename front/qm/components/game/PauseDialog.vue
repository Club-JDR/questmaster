<script setup lang="ts">
/**
 * Pause a campaign, or change the day a paused one resumes by itself. The day
 * is optional: without it, the pause lasts until the GM resumes the campaign.
 */
import { ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { firstReturnDay, type GamePage } from "../../gameDetails";
import { LABEL } from "@shared/forms";

const props = defineProps<{ game: GamePage; busy: boolean; error: string }>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ submit: [until: string | null] }>();

const id = useId();
const until = ref("");
const earliest = ref(firstReturnDay());
// As it was on opening: the wording must not change while the dialog closes.
const paused = ref(false);
watch(open, (value) => {
  if (!value) return;
  until.value = props.game.paused_until ?? "";
  earliest.value = firstReturnDay();
  paused.value = !!props.game.paused_at;
});
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="paused ? 'Modifier la pause' : 'Mettre la campagne en pause'"
    icon="ph-pause-circle"
  >
    <form class="mt-4 space-y-3" @submit.prevent="emit('submit', until || null)">
      <p class="text-sm">
        Plus aucun rappel de session ne sera envoyé, et le salon Discord en sera informé. Les
        inscriptions et les sessions prévues ne changent pas.
      </p>
      <div>
        <label :for="id" :class="LABEL">Reprise le (facultatif)</label>
        <input
          :id="id"
          v-model="until"
          type="date"
          class="input input-bordered w-full"
          :min="earliest"
          :aria-describedby="`${id}-hint`"
        />
        <p :id="`${id}-hint`" class="text-sm text-base-content/70 mt-1">
          La campagne reprendra d'elle-même ce jour-là, à 9 h. Sans date, la pause dure jusqu'à ce
          que vous y mettiez fin.
        </p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">
          {{ paused ? "Enregistrer" : "Mettre en pause" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
