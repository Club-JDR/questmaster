<script setup lang="ts">
/** "Leave without saving?" (`unsaved.ts`). Closing it stays on the page. */
import ModalDialog from "@shared/components/ModalDialog.vue";

import { answerLeave, leaveQuestion } from "../unsaved";
</script>

<template>
  <ModalDialog
    v-model:open="leaveQuestion.open"
    title="Modifications non enregistrées"
    icon="ph-warning"
    icon-class="text-warning-accent"
    @closed="answerLeave(false)"
  >
    <p class="py-4">Si vous quittez cette page, ce que vous avez saisi sera perdu.</p>
    <div class="modal-action">
      <button type="button" class="btn btn-ghost" @click="answerLeave(false)">Rester sur la page</button>
      <button type="button" class="btn btn-error" @click="answerLeave(true)">Quitter sans enregistrer</button>
    </div>
  </ModalDialog>
</template>
