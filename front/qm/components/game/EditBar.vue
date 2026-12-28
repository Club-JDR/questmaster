<script setup lang="ts">
/**
 * The bar of the edited announcement, under the header: save or cancel and, when
 * the "Édition" switch is turned off with unsaved changes, what to do with them.
 */
import { nextTick, ref, watch } from "vue";

const props = defineProps<{ dirty: boolean; leaving: boolean; busy: boolean; error: string }>();
const emit = defineEmits<{ save: []; discard: []; stay: [] }>();

const saveButton = ref<HTMLButtonElement | null>(null);
watch(
  () => props.leaving,
  async (leaving) => {
    if (!leaving) return;
    await nextTick();
    saveButton.value?.focus();
  },
);
</script>

<template>
  <section
    data-theme="nuit"
    aria-label="Édition de l'annonce"
    class="edit-bar sticky top-24 z-30 mb-4 rounded-box bg-base-100 text-base-content px-4 py-3"
    @keydown.esc="leaving && emit('stay')"
  >
    <div class="flex flex-wrap items-center gap-2">
      <p class="flex-[1_1_14rem] font-semibold" role="status">
        <template v-if="leaving">Enregistrer vos modifications avant de repasser en lecture ?</template>
        <template v-else-if="dirty">Modifications non enregistrées</template>
        <template v-else>Vous modifiez l'annonce</template>
      </p>
      <button v-if="leaving" type="button" class="btn btn-sm btn-ghost" @click="emit('stay')">
        Continuer l'édition
      </button>
      <button
        type="button"
        class="btn btn-sm"
        :class="leaving ? 'btn-error' : 'btn-ghost'"
        :disabled="busy"
        @click="emit('discard')"
      >
        {{ leaving ? "Abandonner" : "Annuler" }}
      </button>
      <button
        ref="saveButton"
        type="button"
        class="btn btn-success btn-sm"
        :disabled="busy"
        @click="emit('save')"
      >
        Enregistrer
      </button>
    </div>
    <p v-if="error" role="alert" class="text-sm text-error-accent mt-2">{{ error }}</p>
  </section>
</template>
