<script setup lang="ts">
/**
 * A page or an article whatever its status, from a signed, expiring admin
 * link: never indexed nor cached, and a banner says it is a preview.
 */
import type { Site } from "~/composables/usePublicApi";

definePageMeta({ apercu: true });

const route = useRoute();
const { data, error } = await usePublicApi<Site["PublicPreview"]>(
  () => `/public/preview/${encodeURIComponent(String(route.params.token))}/`,
);
if (error.value) {
  const missing = (error.value as { statusCode?: number }).statusCode === 404;
  throw createError({
    statusCode: missing ? 404 : 500,
    statusMessage: missing ? "Page introuvable" : "Erreur",
    fatal: import.meta.client || !missing,
  });
}

useResponseHeader("X-Robots-Tag").value = "noindex, nofollow";
useResponseHeader("Cache-Control").value = "no-store";

const page = computed(() => (data.value?.kind === "page" ? data.value.page : undefined));
const post = computed(() => (data.value?.kind === "post" ? data.value.post : undefined));
if (data.value?.kind === "post") usePostHead(post, true);
else usePageHead(page, true);
</script>

<template>
  <PageView v-if="page" :page="page" />
  <PostView v-else-if="post" :post="post" />
</template>
