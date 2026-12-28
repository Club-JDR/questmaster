<script setup lang="ts">
/**
 * End a project: done, with a summary if any, or abandoned, saying why. The bot
 * writes it in the post and archives it. Finishing it may finish its tasks
 * still open (checked by default); else, and when abandoning it, they stay in
 * the todo.
 */
import { computed, ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { NOTE_MAX, type Project } from "../../admin/projects";
import { LABEL } from "@shared/forms";

const props = defineProps<{ project: Project | null; drop: boolean; busy: boolean; error: string }>();
const emit = defineEmits<{ end: [note: string | null, finishTasks: boolean] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const note = ref("");
const finishTasks = ref(true);
watch(open, (shown) => {
  if (!shown) return;
  note.value = "";
  finishTasks.value = true;
});
const openCount = computed(() => props.project?.tasks.filter((task) => !task.done_at).length ?? 0);
const tasksWords = computed(() => (openCount.value === 1 ? "sa tâche encore ouverte" : `ses ${openCount.value} tâches encore ouvertes`));

const title = computed(() => (props.drop ? "Abandonner le projet" : "Terminer le projet"));
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="drop ? 'ph-prohibit' : 'ph-check-circle'">
    <form class="space-y-3 pt-3" @submit.prevent="emit('end', note.trim() || null, !drop && finishTasks)">
      <p>
        « {{ project?.title }} » : le bot l'écrit dans le post et l'archive. Un message dans le post le rouvre sur Discord,
        pas le projet.
      </p>
      <div>
        <label :for="`${id}-note`" :class="LABEL">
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
      <label v-if="openCount && !drop" class="flex items-center gap-2 cursor-pointer">
        <input v-model="finishTasks" type="checkbox" class="checkbox checkbox-sm" />
        Terminer aussi {{ tasksWords }} dans la todo
      </label>
      <p v-else-if="openCount" class="text-sm text-base-content/70">
        {{ openCount === 1 ? "Sa tâche encore ouverte reste" : `Ses ${openCount} tâches encore ouvertes restent` }} dans la
        todo.
      </p>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ drop ? "Abandonner" : "Terminer" }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
