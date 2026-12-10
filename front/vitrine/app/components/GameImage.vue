<script setup lang="ts">
/**
 * An announcement's cover image, decorative (the title says what it is). An
 * announcement without one, or whose image no longer loads (an external URL),
 * shows the brand's backdrop instead.
 */
const props = defineProps<{ src: string | null | undefined }>();

const broken = ref(false);
const img = useTemplateRef<HTMLImageElement>("img");

watch(
  () => props.src,
  () => (broken.value = false),
);
// An error during server rendering's load fires before hydration: missed by @error.
onMounted(() => {
  if (img.value?.complete && img.value.naturalWidth === 0) broken.value = true;
});
</script>

<template>
  <span class="vignette" aria-hidden="true"
    ><img
      v-if="src && !broken"
      ref="img"
      :src="src"
      alt=""
      loading="lazy"
      referrerpolicy="no-referrer"
      @error="broken = true"
  /></span>
</template>
