<script setup lang="ts">
/**
 * A content's SEO score (`_status.html`): colour doubled by an icon and a spoken level (WCAG 1.4.1),
 * with the day it was computed when known.
 */
import { computed } from "vue";

import { fromNaiveUtc, toParisInput } from "@shared/format";

import { SEO_BADGES, seoLevel } from "../../admin/site";

const props = defineProps<{ score: number | null | undefined; checkedAt?: string | null }>();
const shown = computed(() => (props.score == null ? null : SEO_BADGES[seoLevel(props.score)]));
const checked = computed(() => {
  if (!props.checkedAt) return null;
  const [date] = toParisInput(fromNaiveUtc(props.checkedAt)).split("T");
  const [year, month, day] = date!.split("-");
  return `${day}/${month}/${year}`;
});
</script>

<template>
  <span v-if="!shown" class="text-xs text-base-content/70">—<span class="sr-only">pas encore analysé</span></span>
  <span v-else class="badge badge-sm gap-1" :class="shown.badge" :title="checked ? `Calculé le ${checked}` : undefined"
    ><i class="ph" :class="shown.icon" aria-hidden="true"></i> {{ score
    }}<span class="sr-only"> sur 100, {{ shown.said }}<template v-if="checked">, calculé le {{ checked }}</template></span></span
  >
</template>
