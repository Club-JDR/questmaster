<script setup lang="ts">
/**
 * Ask the admins to validate a project (a recap and the day answers are
 * awaited), or close its open validation with the conclusion the bot writes in
 * the post. The page saves; the dialog stays open with `error` when refused.
 */
import { ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";
import { toParisInput } from "@shared/format";

import { CONCLUSION_MAX, RECAP_MAX } from "../../admin/projects";

const props = defineProps<{ closing: boolean; busy: boolean; error: string }>();
const emit = defineEmits<{ ask: [recap: string, dueOn: string]; close: [conclusion: string] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const text = ref("");
const due = ref("");
const today = () => toParisInput(new Date().toISOString()).slice(0, 10);

watch(open, (shown) => {
  if (!shown) return;
  text.value = "";
  due.value = "";
});

function submit(): void {
  if (props.closing) emit("close", text.value.trim());
  else emit("ask", text.value.trim(), due.value);
}
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="closing ? 'Clore la validation' : 'Demander une validation'"
    :icon="closing ? 'ph-seal-check' : 'ph-check-square-offset'"
  >
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <div>
        <label :for="`${id}-text`" class="label text-base-content font-bold">
          {{ closing ? "Conclusion" : "Ce qu'il faut valider" }}
        </label>
        <textarea
          :id="`${id}-text`"
          v-model="text"
          class="textarea w-full"
          rows="4"
          required
          :maxlength="closing ? CONCLUSION_MAX : RECAP_MAX"
          :aria-describedby="`${id}-text-hint`"
        ></textarea>
        <p :id="`${id}-text-hint`" class="text-sm text-base-content/70 mt-1">
          {{
            closing
              ? "Le bot l'écrit dans le post du projet ; les réponses ne se changent plus."
              : "Le bot la poste dans le post du projet avec trois boutons : D'accord, Pas d'accord, Sans avis."
          }}
        </p>
      </div>
      <div v-if="!closing">
        <label :for="`${id}-due`" class="label text-base-content font-bold">Réponses attendues pour le</label>
        <input
          :id="`${id}-due`"
          v-model="due"
          type="date"
          class="input w-full"
          required
          :min="today()"
          :aria-describedby="`${id}-due-hint`"
        />
        <p :id="`${id}-due-hint`" class="text-sm text-base-content/70 mt-1">
          La veille, le bot relance les admins qui n'ont pas répondu. La date ne clôt rien : la personne qui porte le
          projet conclut.
        </p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || !text.trim()">
          {{ closing ? "Clore la validation" : "Demander la validation" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
