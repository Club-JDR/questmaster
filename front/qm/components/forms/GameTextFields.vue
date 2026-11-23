<script setup lang="ts">
/** The description and the extra information (Markdown). */
import { ref } from "vue";

import type { GameFormValues } from "../../gameForm";
import MarkdownEditor from "./MarkdownEditor.vue";

defineProps<{
  /** Show the empty-description error. */
  descriptionInvalid: boolean;
}>();
const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";

const description = ref<InstanceType<typeof MarkdownEditor> | null>(null);
const complement = ref<InstanceType<typeof MarkdownEditor> | null>(null);

defineExpose({ focusDescription: () => description.value?.focus() });
</script>

<template>
  <div class="card bg-base-100 shadow-md" data-tour="post-description">
    <div class="card-body p-4 space-y-3">
      <div class="flex flex-col gap-1">
        <label id="game_description_label" :class="LABEL" @click="description?.focus()">Description du scénario</label>
        <MarkdownEditor
          ref="description"
          v-model="values.description"
          label-id="game_description_label"
          min-height="200px"
          placeholder="Décrivez votre scénario..."
          required
          :invalid="descriptionInvalid"
        />
      </div>
      <div class="flex flex-col gap-1">
        <label id="game_complement_label" :class="LABEL" @click="complement?.focus()">
          Informations complémentaires <span class="font-normal text-xs text-base-content/70">(optionnel)</span>
        </label>
        <MarkdownEditor
          ref="complement"
          v-model="values.complement"
          label-id="game_complement_label"
          min-height="100px"
          placeholder="Places déjà réservées, niveau des personnages, utilisation d'IA ou non, partie ou support en anglais…"
        />
      </div>
    </div>
  </div>
</template>
