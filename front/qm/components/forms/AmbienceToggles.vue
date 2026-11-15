<script setup lang="ts">
/** The ambience switches, shared by the game form and the preferences. */
import { AMBIENCE_OPTIONS } from "../../gameForm";

withDefaults(defineProps<{ inline?: boolean }>(), { inline: false });
const model = defineModel<string[]>({ required: true });
</script>

<template>
  <fieldset>
    <legend class="text-sm font-semibold text-base-content/70 mb-0.5 block">Ambiance</legend>
    <div :class="inline ? 'flex flex-wrap gap-4' : 'space-y-2 mt-1'">
      <label
        v-for="option in AMBIENCE_OPTIONS"
        :key="option.value"
        class="flex items-center gap-2 cursor-pointer select-none"
      >
        <input
          v-model="model"
          type="checkbox"
          class="toggle toggle-primary toggle-sm"
          :name="option.value"
          :value="option.value"
        />
        <span class="text-sm flex items-center gap-1.5">
          <i class="ph" :class="option.icon" aria-hidden="true"></i> {{ option.label }}
        </span>
      </label>
    </div>
  </fieldset>
</template>
