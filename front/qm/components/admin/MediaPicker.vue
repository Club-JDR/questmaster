<script setup lang="ts">
/**
 * An image of the media library (`ui.media_picker`): a select with the chosen
 * image's thumbnail. The images come from `GET /media/images/`; when they
 * cannot be loaded the field says so and keeps the current choice.
 */
import { computed } from "vue";

import { apiGet } from "@shared/api/client";
import { useResource } from "@shared/composables/useResource";
import { LABEL } from "@shared/forms";

const props = defineProps<{ id: string; label: string; help?: string }>();
const selected = defineModel<number | null>({ required: true });

const images = useResource(() => apiGet("/media/images/"));
const preview = computed(
  () => images.data.value?.find((image) => image.id === selected.value)?.thumbnail_url ?? null,
);
const value = computed({
  get: () => (selected.value === null ? "" : String(selected.value)),
  set: (raw: string) => (selected.value = raw ? Number(raw) : null),
});
const helpId = computed(() => `${props.id}_help`);
</script>

<template>
  <div class="flex flex-col gap-1">
    <label :for="id" :class="LABEL"
      >{{ label }}
      <span v-if="help" :id="helpId" class="font-normal text-xs text-base-content/70">({{ help }})</span></label
    >
    <div class="flex items-center gap-3">
      <img
        v-if="preview"
        :src="preview"
        alt=""
        width="64"
        height="64"
        class="w-16 h-16 object-cover rounded border border-base-300"
      />
      <select
        :id="id"
        v-model="value"
        class="select select-bordered w-full"
        :aria-describedby="help ? helpId : undefined"
        :disabled="images.state.value === 'loading'"
      >
        <option value="">Aucune image</option>
        <option
          v-if="images.state.value !== 'ready' && selected !== null"
          :value="String(selected)"
        >
          Image n° {{ selected }}
        </option>
        <option v-for="image in images.data.value ?? []" :key="image.id" :value="String(image.id)">
          {{ image.alt_text || "Image décorative" }} · {{ image.original_name }}
        </option>
      </select>
    </div>
    <p v-if="images.state.value === 'failed'" role="alert" class="text-sm text-error-accent">
      Impossible de charger la médiathèque.
    </p>
    <a href="/admin/media/" target="_blank" rel="noopener" class="link text-xs w-fit"
      >Ajouter une image à la médiathèque (nouvel onglet)</a
    >
  </div>
</template>
