<script setup lang="ts">
/** A content's SEO score (`_status.html`): colour doubled by an icon and a spoken level (WCAG 1.4.1). */
import { computed } from "vue";

import { SEO_BADGES, seoLevel } from "../../admin/site";

const props = defineProps<{ score: number | null | undefined }>();
const shown = computed(() => (props.score == null ? null : SEO_BADGES[seoLevel(props.score)]));
</script>

<template>
  <span v-if="!shown" class="text-xs text-base-content/70">—<span class="sr-only">pas encore analysé</span></span>
  <span v-else class="badge badge-sm gap-1" :class="shown.badge"
    ><i class="ph" :class="shown.icon" aria-hidden="true"></i> {{ score
    }}<span class="sr-only"> sur 100, {{ shown.said }}</span></span
  >
</template>
