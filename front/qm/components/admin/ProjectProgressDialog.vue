<script setup lang="ts">
/**
 * Tell where an admin project stands, in its post: share a piece of news
 * (« Informer »), put it on hold saying what it waits for, or resume it with a
 * message if any. The bot posts it under the admin's name, and the project's
 * log keeps it. The page saves; the dialog stays open with `error` when refused.
 */
import { computed, ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { INFO_MAX, NOTE_MAX, type Project } from "../../admin/projects";
import { LABEL } from "@shared/forms";

/** `inform` shares news, `hold` puts it on hold, `resume` puts it back under way. */
export type ProgressMode = "inform" | "hold" | "resume";

const props = defineProps<{ project: Project | null; mode: ProgressMode; busy: boolean; error: string }>();
const emit = defineEmits<{ save: [note: string | null] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const note = ref("");
watch(open, (shown) => {
  if (shown) note.value = "";
});

const WORDS: Record<ProgressMode, { title: string; icon: string; label: string; hint: string; submit: string }> = {
  inform: {
    title: "Informer",
    icon: "ph-megaphone",
    label: "L'info à partager",
    hint: "Le bot la poste dans le post du projet, à votre nom, sans mentionner personne. Le journal du projet la garde : on suit le projet sans relire toute la discussion.",
    submit: "Informer",
  },
  hold: {
    title: "Mettre le projet en attente",
    icon: "ph-hourglass-medium",
    label: "En attente de quoi ?",
    hint: "Une réponse, un budget, une décision… Le bot l'écrit dans le post, l'étiquette passe à « En attente », et aucun rappel n'est envoyé d'ici la reprise.",
    submit: "Mettre en attente",
  },
  resume: {
    title: "Reprendre le projet",
    icon: "ph-play",
    label: "Un mot pour la reprise (facultatif)",
    hint: "Le projet repasse en cours. Le bot l'écrit dans le post, avec votre message s'il y en a un.",
    submit: "Reprendre",
  },
};
const words = computed(() => WORDS[props.mode]);
const required = computed(() => props.mode !== "resume");
</script>

<template>
  <ModalDialog v-model:open="open" :title="words.title" :icon="words.icon">
    <form class="space-y-3 pt-3" @submit.prevent="emit('save', note.trim() || null)">
      <p v-if="mode === 'resume' && project?.waiting_for">
        « {{ project.title }} » attendait : {{ project.waiting_for }}
      </p>
      <div>
        <label :for="`${id}-note`" :class="LABEL">{{ words.label }}</label>
        <textarea
          :id="`${id}-note`"
          v-model="note"
          class="textarea w-full"
          :rows="mode === 'inform' ? 5 : 3"
          :required="required"
          :maxlength="mode === 'inform' ? INFO_MAX : NOTE_MAX"
          :aria-describedby="`${id}-note-hint`"
        ></textarea>
        <p :id="`${id}-note-hint`" class="text-sm text-base-content/70 mt-1">{{ words.hint }}</p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || (required && !note.trim())">
          {{ words.submit }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
