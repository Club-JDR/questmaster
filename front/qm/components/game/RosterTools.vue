<script setup lang="ts">
/**
 * The GM's tools under the players: confirm the removal of the marked ones,
 * add a member by name or Discord ID (the field stays open for the next one).
 */
import { computed, nextTick, ref } from "vue";

import type { Schemas } from "@shared/api/client";
import UserTypeahead from "@shared/components/UserTypeahead.vue";

const props = defineProps<{
  marked: Schemas["PublicUser"][];
  busy: boolean;
  error: string;
  /** Adds a member; whether it worked. */
  add: (id: string) => Promise<boolean>;
}>();
const adding = defineModel<boolean>("adding", { required: true });
const emit = defineEmits<{ remove: []; cancel: [] }>();

const count = computed(
  () => `${props.marked.length} joueur·euse${props.marked.length > 1 ? "s" : ""}`,
);
const names = computed(() => props.marked.map((player) => player.name).join(", "));

const typeahead = ref<InstanceType<typeof UserTypeahead> | null>(null);
const confirmButton = ref<HTMLButtonElement | null>(null);

async function submit(): Promise<void> {
  const id = typeahead.value?.resolve();
  if (!id || props.busy) return;
  if (await props.add(id)) typeahead.value?.clear();
  typeahead.value?.focus();
}

defineExpose({
  focusField: () => nextTick(() => typeahead.value?.focus()),
  focusConfirm: () => nextTick(() => confirmButton.value?.focus()),
});
</script>

<template>
  <!-- Always rendered: a live region inserted with its text is often not announced. -->
  <p role="status" class="sr-only">{{ marked.length ? `${count} à retirer` : "" }}</p>
  <div
    v-if="marked.length"
    id="roster-removal"
    role="group"
    aria-label="Retirer des joueur·euses"
    class="mt-3 rounded-box border border-base-300 p-3 text-sm space-y-2"
  >
    <p>
      Retirer {{ count }} : <strong>{{ names }}</strong>
    </p>
    <div class="flex gap-2">
      <button
        ref="confirmButton"
        type="button"
        class="btn btn-error btn-sm flex-1"
        :disabled="busy"
        @click="emit('remove')"
      >
        Retirer
      </button>
      <button type="button" class="btn btn-sm btn-ghost flex-1" :disabled="busy" @click="emit('cancel')">Annuler</button>
    </div>
  </div>

  <form
    v-if="adding"
    id="roster-add"
    class="mt-3 space-y-2"
    @submit.prevent="submit"
    @keydown.esc="adding = false"
  >
    <UserTypeahead
      ref="typeahead"
      input-id="add-player"
      label="Rechercher un·e joueur·euse"
      placeholder="Nom ou ID Discord"
    />
    <div class="flex gap-2">
      <button type="submit" class="btn btn-primary btn-sm flex-1 gap-1" :disabled="busy">
        <i class="ph ph-user-plus" aria-hidden="true"></i> Ajouter
      </button>
      <button type="button" class="btn btn-sm btn-ghost flex-1" @click="adding = false">Fermer</button>
    </div>
    <p class="text-xs text-base-content/70">
      <a
        href="https://support.discord.com/hc/fr/articles/206346498"
        target="_blank"
        rel="noopener noreferrer"
        class="link"
        >Trouver un ID Discord<span class="sr-only"> (nouvel onglet)</span></a
      >
    </p>
  </form>
  <p v-if="error" role="alert" class="text-sm text-error-accent mt-2">{{ error }}</p>
</template>
