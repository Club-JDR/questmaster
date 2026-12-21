<script setup lang="ts">
/**
 * The types of project, each a tag of the projects' forum: add, rename, delete
 * one no project has. Each change is saved at once; `error` says a refusal.
 */
import { ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

import { KIND_MAX, type ProjectKind } from "../../admin/projects";

const props = defineProps<{ kinds: ProjectKind[]; busy: boolean; error: string }>();
const emit = defineEmits<{
  add: [name: string, sent: () => void];
  rename: [kind: ProjectKind, name: string];
  remove: [kind: ProjectKind];
}>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const names = ref<Record<number, string>>({});
const added = ref("");
watch(
  [open, () => props.kinds],
  () => {
    names.value = Object.fromEntries(props.kinds.map((kind) => [kind.id, kind.name]));
  },
  { immediate: true },
);

function rename(kind: ProjectKind): void {
  const name = names.value[kind.id]?.trim() ?? "";
  if (name && name !== kind.name) emit("rename", kind, name);
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Types de projet" icon="ph-tag">
    <div class="space-y-3 pt-3">
      <p>Chaque type est une étiquette du forum des projets : la renommer ici la renomme sur Discord.</p>
      <ul class="space-y-2">
        <li v-for="kind in kinds" :key="kind.id">
          <form class="flex gap-2" @submit.prevent="rename(kind)">
            <label :for="`${id}-${kind.id}`" class="sr-only">Nom du type {{ kind.name }}</label>
            <input
              :id="`${id}-${kind.id}`"
              v-model="names[kind.id]"
              class="input input-sm grow"
              required
              pattern=".*\S.*"
              :maxlength="KIND_MAX"
            />
            <button type="submit" class="btn btn-sm" :disabled="busy">Renommer</button>
            <button
              type="button"
              class="btn btn-sm btn-ghost"
              :aria-label="`Supprimer ${kind.name}`"
              :disabled="busy"
              @click="emit('remove', kind)"
            >
              <i class="ph ph-trash" aria-hidden="true"></i>
            </button>
          </form>
        </li>
      </ul>
      <form class="flex gap-2" @submit.prevent="emit('add', added.trim(), () => (added = ''))">
        <label :for="`${id}-new`" class="sr-only">Nouveau type</label>
        <input
          :id="`${id}-new`"
          v-model="added"
          class="input input-sm grow"
          placeholder="Nouveau type"
          required
          pattern=".*\S.*"
          :maxlength="KIND_MAX"
        />
        <button type="submit" class="btn btn-sm btn-primary" :disabled="busy">Ajouter</button>
      </form>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Fermer</button>
      </div>
    </div>
  </ModalDialog>
</template>
