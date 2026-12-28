<script setup lang="ts">
/**
 * Ask the admins for a decision from QuestMaster, as `/decision` does on Discord:
 * the subject, what is decided, a link and the end (Paris time, 3 days by
 * default). The bot posts it; the dialog stays open with `error` when refused.
 */
import { ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { toParisInput } from "@shared/format";

import { DEFAULT_DAYS, DETAIL_MAX, LINK_MAX, SUBJECT_MAX } from "../../admin/decisions";

defineProps<{ busy: boolean; error: string }>();
const emit = defineEmits<{ ask: [decision: Schemas["DecisionInput"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const subject = ref("");
const detail = ref("");
const link = ref("");
const endsAt = ref("");
watch(open, (shown) => {
  if (!shown) return;
  subject.value = detail.value = link.value = "";
  endsAt.value = toParisInput(new Date(Date.now() + DEFAULT_DAYS * 86_400_000).toISOString());
});

function submit(): void {
  emit("ask", {
    subject: subject.value.trim(),
    detail: detail.value.trim(),
    link: link.value.trim() || null,
    ends_at: endsAt.value,
  });
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Demander une décision" icon="ph-gavel">
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <p>Le bot la poste dans le salon des décisions ; chaque admin vote sur Discord.</p>
      <div>
        <label :for="`${id}-subject`" class="label text-base-content font-bold">Sujet</label>
        <input :id="`${id}-subject`" v-model="subject" class="input w-full" required :maxlength="SUBJECT_MAX" />
      </div>
      <div>
        <label :for="`${id}-detail`" class="label text-base-content font-bold">Ce qui est décidé si c'est acté</label>
        <textarea :id="`${id}-detail`" v-model="detail" class="textarea w-full" rows="4" required :maxlength="DETAIL_MAX"></textarea>
      </div>
      <div>
        <label :for="`${id}-link`" class="label text-base-content font-bold">Lien du message (facultatif)</label>
        <input :id="`${id}-link`" v-model="link" type="url" class="input w-full" :maxlength="LINK_MAX" placeholder="https://" />
      </div>
      <div>
        <label :for="`${id}-end`" class="label text-base-content font-bold">Fin du vote</label>
        <input
          :id="`${id}-end`"
          v-model="endsAt"
          type="datetime-local"
          class="input w-full"
          required
          :aria-describedby="`${id}-end-hint`"
        />
        <p :id="`${id}-end-hint`" class="text-sm text-base-content/70 mt-1">Entre 24 heures et 30 jours, heure de Paris.</p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">Demander</button>
      </div>
    </form>
  </ModalDialog>
</template>
