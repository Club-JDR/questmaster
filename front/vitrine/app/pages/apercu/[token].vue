<script setup lang="ts">
/**
 * A page or an article whatever its status, from a signed, expiring admin
 * link: never indexed nor cached, and a banner says it is a preview.
 */
import type { Site } from "~/composables/usePublicApi";

definePageMeta({ apercu: true });

const data = await usePreview<Site["PublicPreview"]>((token) => `/public/preview/${token}/`);

const page = computed(() => (data.value?.kind === "page" ? data.value.page : undefined));
const post = computed(() => (data.value?.kind === "post" ? data.value.post : undefined));
if (data.value?.kind === "post") usePostHead(post, true);
else usePageHead(page, true);
</script>

<template>
  <PageView v-if="page" :page="page" />
  <PostView v-else-if="post" :post="post" />
</template>
