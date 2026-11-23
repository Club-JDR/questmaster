<script setup lang="ts">
/** A page's or article's visual, heading its text. */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ image: Site["PublicImage"] }>();
</script>

<template>
  <img
    class="couverture"
    :src="image.src"
    :srcset="image.srcset"
    sizes="(max-width: 900px) 100vw, 860px"
    :alt="image.alt"
    :width="image.width ?? undefined"
    :height="image.height ?? undefined"
  />
</template>
