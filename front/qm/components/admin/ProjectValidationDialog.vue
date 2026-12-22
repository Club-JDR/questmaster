<script setup lang="ts">
/**
 * Ask the admins' opinion on a project (a consultation or a validation: a recap
 * and the day answers are awaited; a piece of news is « Informer »'s);
 * close the open request (a consultation with its conclusion, a validation
 * counted now, its conclusion optional); or write the conclusion of a
 * validation closed without one. The bot writes it in the post. The page
 * saves; the dialog stays open with `error` when refused.
 */
import { computed, ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";
import { toParisInput } from "@shared/format";

import { CONCLUSION_MAX, RECAP_MAX, REQUEST_KINDS, type ProjectRequestKind } from "../../admin/projects";

/** `ask` a new request, `close` the open one (of `closingKind`), `conclude` a closed validation. */
export type ValidationDialogMode = "ask" | "close" | "conclude";

const props = defineProps<{ mode: ValidationDialogMode; closingKind: ProjectRequestKind; busy: boolean; error: string }>();
const emit = defineEmits<{
  ask: [kind: ProjectRequestKind, recap: string, dueOn: string | null];
  close: [conclusion: string | null];
}>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const kind = ref<ProjectRequestKind>("consultation");
const text = ref("");
const due = ref("");
const asking = computed(() => props.mode === "ask");
// Closing a validation counts it now: its conclusion may come later.
const optional = computed(() => props.mode === "close" && props.closingKind === "validation");
const today = () => toParisInput(new Date().toISOString()).slice(0, 10);

const title = computed(() => {
  if (asking.value) return "Demander un avis";
  if (props.mode === "conclude") return "Conclure la validation";
  return optional.value ? "Clore la validation maintenant" : "Clore la demande d'avis";
});
const hint = computed(() => {
  if (asking.value) {
    return "Le bot la poste dans le post du projet avec quatre boutons : D'accord, Suggestion, Objection, Sans avis. Une objection dit sa raison, que le bot écrit dans le post pour en discuter.";
  }
  if (optional.value) {
    return "Facultative : les réponses sont comptées maintenant, et le bot écrit le résultat dans le post avec la conclusion s'il y en a une. Elle peut aussi s'écrire plus tard.";
  }
  return "Le bot l'écrit dans le post du projet ; les réponses ne se changent plus.";
});

watch(open, (shown) => {
  if (!shown) return;
  kind.value = "consultation";
  text.value = "";
  due.value = "";
});

function submit(): void {
  if (!asking.value) emit("close", text.value.trim() || null);
  else emit("ask", kind.value, text.value.trim(), due.value);
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="asking ? 'ph-check-square-offset' : 'ph-seal-check'">
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <fieldset v-if="asking">
        <legend class="label text-base-content font-bold">Type de demande</legend>
        <div class="space-y-2">
          <label v-for="(about, value) in REQUEST_KINDS" :key="value" class="flex items-start gap-2 cursor-pointer">
            <input
              v-model="kind"
              type="radio"
              class="radio radio-sm mt-0.5"
              :name="`${id}-kind`"
              :value="value"
              :aria-describedby="`${id}-kind-${value}`"
            />
            <span>
              <span class="font-bold">{{ about.label }}</span>
              <span :id="`${id}-kind-${value}`" class="block text-sm text-base-content/70">{{ about.hint }}</span>
            </span>
          </label>
        </div>
      </fieldset>
      <div>
        <label :for="`${id}-text`" class="label text-base-content font-bold">
          {{ !asking ? (optional ? "Conclusion (facultative)" : "Conclusion") : "Ce sur quoi vous demandez un avis" }}
        </label>
        <textarea
          :id="`${id}-text`"
          v-model="text"
          class="textarea w-full"
          rows="4"
          :required="!optional"
          :maxlength="asking ? RECAP_MAX : CONCLUSION_MAX"
          :aria-describedby="`${id}-text-hint`"
        ></textarea>
        <p :id="`${id}-text-hint`" class="text-sm text-base-content/70 mt-1">{{ hint }}</p>
      </div>
      <div v-if="asking">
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
          La veille, le bot relance les admins qui n'ont pas répondu. Une validation se clôt d'elle-même après cette date.
        </p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || (!optional && !text.trim())">
          {{ asking ? "Demander l'avis" : mode === "conclude" ? "Conclure" : optional ? "Clore maintenant" : "Clore la demande" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
