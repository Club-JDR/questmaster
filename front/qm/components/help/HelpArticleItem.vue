<script setup lang="ts">
/** An article of the help centre in a list: its question as a link, its short answer under it. */
import { RouterLink } from "vue-router";

import { articlePath, AUDIENCE_LABELS, SOURCE_LABELS, type HelpSummary } from "../../help";

defineProps<{
  article: HelpSummary;
  /** Say which source it comes from (search results, mixed lists). */
  withSource?: boolean;
}>();
</script>

<template>
  <article class="card bg-base-100">
    <div class="card-body p-4 gap-2">
      <h3 class="font-bold text-lg leading-snug">
        <RouterLink :to="articlePath(article)" class="link link-hover">{{ article.title }}</RouterLink>
      </h3>
      <p class="flex flex-wrap gap-2 text-sm text-base-content/70">
        <span v-if="withSource">{{ SOURCE_LABELS[article.source] }} ·</span>
        <span>{{ article.category }}</span>
        <span v-if="article.audience !== 'all'" class="badge badge-outline badge-sm">
          {{ AUDIENCE_LABELS[article.audience] }}
        </span>
      </p>
      <!-- eslint-disable vue/no-v-html -- sanitized by the API (core/web/markdown.py) -->
      <div class="prose prose-sm max-w-none" v-html="article.summary_html"></div>
      <!-- eslint-enable vue/no-v-html -->
    </div>
  </article>
</template>
