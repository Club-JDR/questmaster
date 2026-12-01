<script setup lang="ts">
/**
 * News article tiles: date, title and (optionally) the excerpt. The title
 * comes first in the link, as a heading, for screen readers (links list,
 * heading navigation); the date is shown above it.
 */
import type { Site } from "~/composables/usePublicApi";

withDefaults(
  defineProps<{ posts: Site["PublicPostSummary"][]; excerpts?: boolean; level?: 2 | 3 }>(),
  { excerpts: true, level: 3 },
);
</script>

<template>
  <div class="actus">
    <NuxtLink v-for="post in posts" :key="post.slug" class="actu" :to="post.path">
      <component :is="`h${level}`" class="actu-titre">{{ post.title }}</component>
      <time :datetime="isoDay(post.published_at)">{{ dateFr(post.published_at) }}</time>
      <span v-if="excerpts && post.excerpt" class="actu-extrait">{{ post.excerpt }}</span>
    </NuxtLink>
  </div>
</template>
