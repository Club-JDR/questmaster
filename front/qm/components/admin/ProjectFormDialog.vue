<script setup lang="ts">
/**
 * Write an admin project: a new one (the bot opens its post, or keeps a post of
 * the forum given by its link), or an open one's title, type, status (idea or
 * under way: on hold, it is resumed from its card), person in charge, deadline
 * (recalled in its post, never before the day of one of its open tasks) and
 * idle period. Its short labels keep their details
 * in hints, so that two columns never overflow. The page saves; the dialog
 * stays open with `error` when it is refused.
 */
import { computed, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { formatDate } from "@shared/format";

import {
  IDLE_DAYS_DEFAULT,
  IDLE_DAYS_MAX,
  OPEN_STATUSES,
  OPENING_MAX,
  type Project,
  type ProjectKind,
  isClosed,
  STATUSES,
  TITLE_MAX,
} from "../../admin/projects";

const props = defineProps<{
  project: Project | null;
  kinds: ProjectKind[];
  admins: Schemas["PublicUser"][];
  me: string;
  busy: boolean;
  error: string;
}>();
type OpenStatus = NonNullable<Schemas["ProjectUpdate"]["status"]>;
const emit = defineEmits<{ create: [project: Schemas["ProjectInput"]]; change: [changes: Schemas["ProjectUpdate"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const title = ref("");
const kindId = ref<number | null>(null);
const status = ref<OpenStatus>("idea");
const leadId = ref("");
const due = ref("");
const idleDays = ref(IDLE_DAYS_DEFAULT);
const opening = ref("");
const post = ref("");
const onHold = computed(() => props.project?.status === "paused");
// The open task due the latest after the deadline written: the deadline cannot be before it.
const heldBy = computed(() => {
  const later = (props.project?.tasks ?? []).filter((task) => !task.done_at && task.due_on && due.value && task.due_on > due.value);
  return later.sort((a, b) => b.due_on!.localeCompare(a.due_on!))[0] ?? null;
});

watch(open, (shown) => {
  if (!shown) return;
  const project = props.project;
  title.value = project?.title ?? "";
  kindId.value = project?.kind.id ?? props.kinds[0]?.id ?? null;
  status.value = project && !isClosed(project) ? (project.status as OpenStatus) : "idea";
  const meAdmin = props.admins.some((admin) => admin.id === props.me);
  const newLead = meAdmin ? props.me : "";
  leadId.value = project ? (project.lead?.id ?? "") : newLead;
  due.value = project?.due_on ?? "";
  idleDays.value = project?.idle_days ?? IDLE_DAYS_DEFAULT;
  opening.value = "";
  post.value = "";
});

function submit(): void {
  if (heldBy.value) return;
  const written = {
    title: title.value.trim(),
    kind_id: kindId.value!,
    lead_id: leadId.value || null,
    due_on: due.value || null,
    idle_days: idleDays.value,
  };
  if (props.project) emit("change", onHold.value ? written : { ...written, status: status.value });
  else {
    const fresh = { opening: opening.value.trim() || null, post: post.value.trim() || null };
    emit("create", { ...written, ...fresh });
  }
}
</script>

<template>
  <ModalDialog
    v-model:open="open"
    :title="project ? 'Modifier le projet' : 'Nouveau projet'"
    :icon="project ? 'ph-pencil-simple' : 'ph-plus-circle'"
  >
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <div>
        <label :for="`${id}-title`" class="label text-base-content font-bold">Titre</label>
        <input :id="`${id}-title`" v-model="title" class="input w-full" required pattern=".*\S.*" :maxlength="TITLE_MAX" />
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        <div>
          <label :for="`${id}-kind`" class="label text-base-content font-bold">Type</label>
          <select :id="`${id}-kind`" v-model="kindId" class="select w-full" required>
            <option v-for="kind in kinds" :key="kind.id" :value="kind.id">{{ kind.name }}</option>
          </select>
        </div>
        <div v-if="project && !onHold">
          <label :for="`${id}-status`" class="label text-base-content font-bold">Statut</label>
          <select :id="`${id}-status`" v-model="status" class="select w-full" :aria-describedby="`${id}-status-hint`">
            <option v-for="key in OPEN_STATUSES" :key="key" :value="key">{{ STATUSES[key] }}</option>
          </select>
          <p :id="`${id}-status-hint`" class="text-sm text-base-content/70 mt-1">Repris en étiquette du post.</p>
        </div>
        <div>
          <label :for="`${id}-lead`" class="label text-base-content font-bold">Porté par</label>
          <select :id="`${id}-lead`" v-model="leadId" class="select w-full">
            <option value="">Personne pour l'instant</option>
            <option v-for="admin in admins" :key="admin.id" :value="admin.id">{{ admin.name }}</option>
          </select>
        </div>
        <div>
          <label :for="`${id}-due`" class="label text-base-content font-bold">Échéance (facultatif)</label>
          <input
            :id="`${id}-due`"
            v-model="due"
            type="date"
            class="input w-full"
            :aria-invalid="Boolean(heldBy)"
            :aria-describedby="heldBy ? `${id}-due-held ${id}-due-hint` : `${id}-due-hint`"
          />
          <p v-if="heldBy" :id="`${id}-due-held`" role="alert" class="text-sm text-error-accent mt-1" data-deadline-held>
            La tâche « {{ heldBy.title }} » est prévue le {{ formatDate(heldBy.due_on!, "long") }} : choisissez une
            échéance après, ou avancez d'abord la tâche dans la todo.
          </p>
          <p :id="`${id}-due-hint`" class="text-sm text-base-content/70 mt-1">
            Le bot la rappelle dans le post deux jours avant, et le lendemain si elle passe.
          </p>
        </div>
        <div>
          <label :for="`${id}-idle`" class="label text-base-content font-bold">En sommeil après</label>
          <input
            :id="`${id}-idle`"
            v-model.number="idleDays"
            type="number"
            class="input w-full"
            required
            min="1"
            :max="IDLE_DAYS_MAX"
            :aria-describedby="`${id}-idle-hint`"
          />
          <p :id="`${id}-idle-hint`" class="text-sm text-base-content/70 mt-1">
            En jours sans message : le bot demande alors s'il continue. Ses propres messages ne comptent pas.
          </p>
        </div>
      </div>
      <template v-if="!project">
        <div>
          <label :for="`${id}-opening`" class="label text-base-content font-bold">Premier message du post (facultatif)</label>
          <textarea :id="`${id}-opening`" v-model="opening" class="textarea w-full" rows="4" :maxlength="OPENING_MAX"></textarea>
        </div>
        <div>
          <label :for="`${id}-post`" class="label text-base-content font-bold">Post existant du forum (facultatif)</label>
          <input
            :id="`${id}-post`"
            v-model="post"
            class="input w-full"
            inputmode="url"
            :aria-describedby="`${id}-post-hint`"
          />
          <p :id="`${id}-post-hint`" class="text-sm text-base-content/70 mt-1">
            Son lien : le bot le garde au lieu d'en ouvrir un, et lui met ses étiquettes.
          </p>
        </div>
      </template>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">
          {{ project ? "Enregistrer" : post.trim() ? "Créer et suivre le post" : "Créer et ouvrir le post" }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
