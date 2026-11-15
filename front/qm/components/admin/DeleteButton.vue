<script setup lang="ts">
/**
 * A row's delete button (`ui.delete_button`): asks for confirmation in a
 * dialog, then emits `confirm`. The page deletes and reports the outcome.
 */
import { ref } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

withDefaults(defineProps<{ name: string; question?: string; busy?: boolean }>(), {
  question: "Confirmer la suppression ?",
  busy: false,
});
const emit = defineEmits<{ confirm: [] }>();

const open = ref(false);

function confirm(): void {
  open.value = false;
  emit("confirm");
}
</script>

<template>
  <button
    type="button"
    class="btn btn-ghost btn-xs text-error"
    :aria-label="`Supprimer ${name}`"
    :title="`Supprimer ${name}`"
    :disabled="busy"
    @click="open = true"
  >
    <i class="ph ph-trash" aria-hidden="true"></i>
  </button>
  <ModalDialog v-model:open="open" :title="`Supprimer ${name}`" icon="ph-trash" icon-class="text-error">
    <p class="py-4 text-left whitespace-normal">{{ question }}</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
      <button type="button" class="btn btn-error" @click="confirm">Supprimer</button>
    </div>
  </ModalDialog>
</template>
