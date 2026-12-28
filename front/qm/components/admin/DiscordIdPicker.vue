<script setup lang="ts">
/**
 * A Discord id chosen by name: the server's channels (by category), forums or roles,
 * as the scheduler last read them (`discordDirectory.ts`). « Autre (saisir un ID) »
 * opens a field for an id the list lacks; with nothing read yet, it is that field alone.
 * The parent's `<label>` names the first control (`inputId`).
 */
import { computed, ref, watch } from "vue";

import type { PickOption } from "../../admin/discordDirectory";
import { LABEL } from "@shared/forms";

const props = withDefaults(
  defineProps<{
    inputId: string;
    options: PickOption[];
    /** The first option, which saves nothing (« — Aucun — », the environment's value…). */
    emptyLabel?: string;
    describedby?: string;
    required?: boolean;
  }>(),
  { emptyLabel: "— Aucun —", describedby: undefined, required: false },
);
const model = defineModel<string>({ required: true });

const OTHER = "__other__";
const known = (id: string) => props.options.some((option) => option.id === id);
// An id the list lacks stays typed by hand.
const other = ref(Boolean(model.value) && !known(model.value));
watch(
  () => props.options,
  () => {
    if (model.value && !known(model.value)) other.value = true;
  },
);

const groups = computed(() => {
  const byGroup = new Map<string, PickOption[]>();
  for (const option of props.options) {
    const group = option.group ?? "";
    byGroup.set(group, [...(byGroup.get(group) ?? []), option]);
  }
  return [...byGroup];
});

const choice = computed({
  get: () => (other.value ? OTHER : model.value),
  set: (value: string) => {
    other.value = value === OTHER;
    if (!other.value) model.value = value;
  },
});
</script>

<template>
  <input
    v-if="!options.length"
    :id="inputId"
    v-model="model"
    type="text"
    inputmode="numeric"
    class="input input-bordered w-full font-mono"
    autocomplete="off"
    placeholder="123456789012345678"
    :required="required"
    :aria-describedby="describedby"
  />
  <template v-else>
    <select :id="inputId" v-model="choice" class="select select-bordered w-full" :required="required && !other" :aria-describedby="describedby">
      <option value="">{{ emptyLabel }}</option>
      <template v-for="[group, items] in groups" :key="group">
        <optgroup v-if="group" :label="group">
          <option v-for="option in items" :key="option.id" :value="option.id">{{ option.name }}</option>
        </optgroup>
        <template v-else>
          <option v-for="option in items" :key="option.id" :value="option.id">{{ option.name }}</option>
        </template>
      </template>
      <option :value="OTHER">Autre (saisir un ID)…</option>
    </select>
    <div v-if="other" class="flex flex-col gap-1 mt-2">
      <label :for="`${inputId}_raw`" :class="LABEL">ID Discord</label>
      <input
        :id="`${inputId}_raw`"
        v-model="model"
        type="text"
        inputmode="numeric"
        class="input input-bordered w-full font-mono"
        autocomplete="off"
        placeholder="123456789012345678"
        :required="required"
      />
    </div>
  </template>
</template>
