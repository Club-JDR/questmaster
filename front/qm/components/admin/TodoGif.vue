<script setup lang="ts">
/**
 * A GIF an admin sends: played only when asked (it loops), or a link when the
 * address is a page (Tenor, Giphy), which Discord previews by itself.
 */
import { computed } from "vue";

import { isPicture } from "../../admin/todos";

const props = defineProps<{ url: string }>();
const picture = computed(() => isPicture(props.url));
</script>

<template>
  <details v-if="picture" class="text-sm">
    <summary class="link w-fit cursor-pointer py-1">Voir le GIF</summary>
    <img :src="url" alt="Le GIF envoyé au membre" class="mt-2 max-h-40 max-w-full rounded-box" loading="lazy" referrerpolicy="no-referrer" />
  </details>
  <a v-else :href="url" class="link text-sm break-all" target="_blank" rel="noopener noreferrer">Voir le GIF (nouvel onglet)</a>
</template>
