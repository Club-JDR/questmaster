<script setup lang="ts">
/** News article tiles: date, title and (optionally) the excerpt. */
import type { Site } from "~/composables/usePublicApi";

withDefaults(defineProps<{ posts: Site["PublicPostSummary"][]; excerpts?: boolean }>(), {
  excerpts: true,
});
</script>

<template>
  <div class="actus">
    <NuxtLink v-for="post in posts" :key="post.slug" class="actu" :to="post.path">
      <time :datetime="isoDay(post.published_at)">{{ dateFr(post.published_at) }}</time>
      <b>{{ post.title }}</b>
      <span v-if="excerpts && post.excerpt">{{ post.excerpt }}</span>
    </NuxtLink>
  </div>
</template>
