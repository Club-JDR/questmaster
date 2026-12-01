<script setup lang="ts">
/**
 * Preview cards of sub-pages: sharing image, title and summary. The title is
 * a heading, so screen readers find the cards by heading navigation.
 */
import type { Site } from "~/composables/usePublicApi";

withDefaults(defineProps<{ pages: Site["PublicSubpage"][]; level?: 2 | 3 }>(), { level: 3 });
</script>

<template>
  <ul class="sous-pages">
    <li v-for="sub in pages" :key="sub.path">
      <NuxtLink class="card rubrique" :to="sub.path">
        <img
          v-if="sub.image"
          :src="sub.image.src_card"
          :srcset="sub.image.srcset"
          sizes="(max-width: 700px) 100vw, 380px"
          alt=""
          loading="lazy"
          :width="sub.image.width ?? undefined"
          :height="sub.image.height ?? undefined"
        />
        <div class="card-body rubrique-corps">
          <component :is="`h${level}`" class="rubrique-titre">{{ sub.title }}</component>
          <span v-if="sub.summary">{{ sub.summary }}</span>
          <span class="rubrique-lien" aria-hidden="true">Découvrir →</span>
        </div>
      </NuxtLink>
    </li>
  </ul>
</template>
