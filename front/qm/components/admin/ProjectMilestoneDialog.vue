<script setup lang="ts">
/**
 * Write a project's milestone: a new one, or one changed. Its own person in
 * charge, if any, is whom its reminders call; else the project's. The page
 * saves; the dialog stays open with `error` when it is refused.
 */
import { ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { MILESTONE_TITLE_MAX, type ProjectMilestone } from "../../admin/projects";

const props = defineProps<{
  milestone: ProjectMilestone | null;
  admins: Schemas["PublicUser"][];
  busy: boolean;
  error: string;
}>();
const emit = defineEmits<{ save: [milestone: Schemas["ProjectMilestoneInput"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const title = ref("");
const due = ref("");
const leadId = ref("");

watch(open, (shown) => {
  if (!shown) return;
  title.value = props.milestone?.title ?? "";
  due.value = props.milestone?.due_on ?? "";
  leadId.value = props.milestone?.lead?.id ?? "";
});

function submit(): void {
  emit("save", { title: title.value.trim(), due_on: due.value, lead_id: leadId.value || null });
}
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="milestone ? 'Modifier le jalon' : 'Nouveau jalon'"
    :icon="milestone ? 'ph-pencil-simple' : 'ph-flag'"
  >
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <div>
        <label :for="`${id}-title`" class="label text-base-content font-bold">Titre</label>
        <input
          :id="`${id}-title`"
          v-model="title"
          class="input w-full"
          required
          pattern=".*\S.*"
          :maxlength="MILESTONE_TITLE_MAX"
        />
      </div>
      <div>
        <label :for="`${id}-due`" class="label text-base-content font-bold">Date du jalon</label>
        <input :id="`${id}-due`" v-model="due" type="date" class="input w-full" required />
      </div>
      <div>
        <label :for="`${id}-lead`" class="label text-base-content font-bold">En charge du jalon</label>
        <select :id="`${id}-lead`" v-model="leadId" class="select w-full" :aria-describedby="`${id}-lead-hint`">
          <option value="">La personne qui porte le projet</option>
          <option v-for="admin in admins" :key="admin.id" :value="admin.id">{{ admin.name }}</option>
        </select>
        <p :id="`${id}-lead-hint`" class="text-sm text-base-content/70 mt-1">
          Le bot la mentionne dans le post deux jours avant la date, puis le lendemain si le jalon est dépassé.
        </p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">
          {{ milestone ? "Enregistrer" : "Ajouter le jalon" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
