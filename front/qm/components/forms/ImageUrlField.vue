<script setup lang="ts">
/**
 * The game's image: a direct image URL, previewed as typed. A link that does
 * not load as an image within 4 s is flagged (the preview falls back to the
 * placeholder); an imgur page link is rewritten to its direct image on blur.
 */
import { onBeforeUnmount, ref, useId, watch } from "vue";

import { normalizeImgur, PLACEHOLDER_IMG } from "../../gameForm";

const LOAD_TIMEOUT_MS = 4_000;

const model = defineModel<string>({ required: true });

const inputId = useId();
const errorId = useId();
const preview = ref(PLACEHOLDER_IMG);
const broken = ref(false);
let probe: HTMLImageElement | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;

function stopProbe(): void {
  if (probe) probe.onload = probe.onerror = null;
  probe = null;
  clearTimeout(timer);
}

function fail(): void {
  stopProbe();
  preview.value = PLACEHOLDER_IMG;
  broken.value = true;
}

function check(url: string): void {
  stopProbe();
  broken.value = false;
  if (!url) {
    preview.value = PLACEHOLDER_IMG;
    return;
  }
  const image = new Image();
  probe = image;
  timer = setTimeout(fail, LOAD_TIMEOUT_MS);
  image.onload = () => {
    stopProbe();
    preview.value = url;
  };
  image.onerror = fail;
  image.src = url;
}

watch(model, (value) => check(value.trim()), { immediate: true });
onBeforeUnmount(stopProbe);

function onBlur(): void {
  const trimmed = model.value.trim();
  const normalized = normalizeImgur(trimmed);
  if (normalized !== trimmed) model.value = normalized;
}
</script>

<template>
  <div class="space-y-2">
    <label :for="inputId" class="text-sm font-semibold text-base-content/70 mb-0.5 block">Image</label>
    <img :src="preview" alt="Aperçu de l'image de l'annonce" class="w-full h-36 object-cover rounded-lg" />
    <input
      :id="inputId"
      v-model="model"
      type="url"
      name="img"
      class="input input-bordered input-sm w-full"
      placeholder="https://i.imgur.com/..."
      :aria-invalid="broken || undefined"
      :aria-describedby="broken ? errorId : undefined"
      @blur="onBlur"
    />
    <p v-if="broken" :id="errorId" class="text-xs text-error-accent flex items-center gap-1" role="alert">
      <i class="ph ph-warning" aria-hidden="true"></i>
      Ce lien ne pointe pas vers une image valide. L'image doit s'afficher dans le cadre ci-dessus.
    </p>
    <p class="text-xs text-base-content/70">
      Hébergez votre image sur
      <a href="https://imgur.com/upload" target="_blank" rel="noopener noreferrer" class="link">imgur</a>, puis
      <strong>faites un clic droit sur l'image</strong> et choisissez « Copier l'adresse de l'image ». Collez ce
      <strong>lien direct</strong> ici, et non l'adresse de la page.
    </p>
  </div>
</template>
