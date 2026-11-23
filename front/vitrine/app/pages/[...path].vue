<script setup lang="ts">
/**
 * Everything else: an editable page (`/faq/`, or `/jeux/dnd/` for a
 * sub-page). Any other path, or a page that is not published, may be an old
 * URL kept in the redirections (`/blog/`, `/wp-content/…`); else a 404.
 */
import type { Ref } from "vue";
import type { Site } from "~/composables/usePublicApi";

const MAX_PAGE_DEPTH = 2;

const route = useRoute();
const segments = computed(() => {
  const raw = route.params.path;
  return (Array.isArray(raw) ? raw : [raw]).filter((part): part is string => Boolean(part));
});

let page: Ref<Site["PublicPage"] | undefined> = ref();
if (segments.value.length === 0 || segments.value.length > MAX_PAGE_DEPTH) {
  await answerMissing({ statusCode: 404 });
} else {
  const { data, error } = await usePublicApi<Site["PublicPage"]>(
    () => `/public/pages/${segments.value.map(encodeURIComponent).join("/")}/`,
  );
  if (error.value) await answerMissing(error.value);
  page = data;
}

usePageHead(page);
</script>

<template>
  <PageView v-if="page" :page="page" />
</template>
