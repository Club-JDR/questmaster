<script setup lang="ts">
/** A published news article; an unknown one may have moved (redirections) or 404s. */
import type { Site } from "~/composables/usePublicApi";

const route = useRoute();
const { data, error } = await usePublicApi<Site["PublicPost"]>(
  () => `/public/posts/${encodeURIComponent(String(route.params.slug))}/`,
);
if (error.value) await answerMissing(error.value);

usePostHead(data);
</script>

<template>
  <PostView v-if="data" :post="data" />
</template>
