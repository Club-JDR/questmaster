<script setup lang="ts">
/**
 * End a project: done, with a summary if any, or abandoned, saying why. The bot
 * writes it in the post and archives it.
 */
import { computed, ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { NOTE_MAX, type Project } from "../../admin/projects";

const props = defineProps<{ project: Project | null; drop: boolean; busy: boolean; error: string }>();
const emit = defineEmits<{ end: [note: string | null] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const note = ref("");
watch(open, (shown) => {
  if (shown) note.value = "";
});

const title = computed(() => (props.drop ? "Abandonner le projet" : "Terminer le projet"));
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="drop ? 'ph-prohibit' : 'ph-check-circle'">
    <form class="space-y-3 pt-3" @submit.prevent="emit('end', note.trim() || null)">
      <p>
        « {{ project?.title }} » : le bot l'écrit dans le post et l'archive. Un message dans le post le rouvre sur Discord,
        pas le projet.
      </p>
      <div>
        <label :for="`${id}-note`" class="label text-base-content font-bold">
          {{ drop ? "Pourquoi l'abandonner" : "Ce qui a été fait (facultatif)" }}
        </label>
        <textarea
          :id="`${id}-note`"
          v-model="note"
          class="textarea w-full"
          rows="3"
          :required="drop"
          :maxlength="NOTE_MAX"
        ></textarea>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ drop ? "Abandonner" : "Terminer" }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
