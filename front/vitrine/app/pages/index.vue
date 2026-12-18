<script setup lang="ts">
/** Home page. */
import type { Site } from "~/composables/usePublicApi";

const { data, error } = await usePublicApi<Site["PublicHome"]>("/public/home/");
if (error.value) await answerMissing(error.value);

useSiteSeo({});
</script>

<template>
  <HomeView v-if="data" :data="data" />
</template>
