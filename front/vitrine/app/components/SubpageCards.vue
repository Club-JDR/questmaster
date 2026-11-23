<script setup lang="ts">
/** Preview cards of sub-pages: sharing image, title and summary. */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ pages: Site["PublicSubpage"][] }>();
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
        <span class="card-body rubrique-corps">
          <b>{{ sub.title }}</b>
          <span v-if="sub.summary">{{ sub.summary }}</span>
          <span class="rubrique-lien" aria-hidden="true">Découvrir →</span>
        </span>
      </NuxtLink>
    </li>
  </ul>
</template>
