<script setup lang="ts">
/** An admin list's pager (`ui.pager`): shown from two pages, links keep the search. */
import { computed } from "vue";

import { pageWindow, useListQuery } from "../../admin/lists";

const props = defineProps<{ page: number; pages: number; total: number; label: string }>();

const { pageLink } = useListQuery();
const numbers = computed(() => pageWindow(props.page, props.pages));
</script>

<template>
  <nav v-if="pages > 1" :aria-label="label" class="flex items-center justify-between gap-2 mt-4 flex-wrap">
    <span class="text-sm text-base-content/70">
      {{ total }} résultat{{ total > 1 ? "s" : "" }} — page {{ page }}/{{ pages }}
    </span>
    <ul class="join">
      <li class="join-item">
        <RouterLink v-if="page > 1" class="btn btn-sm" :to="pageLink(page - 1)" aria-label="Page précédente"
          >«</RouterLink
        >
        <span v-else class="btn btn-sm btn-disabled" aria-hidden="true">«</span>
      </li>
      <li v-for="(number, index) in numbers" :key="index" class="join-item">
        <span v-if="number === null" class="btn btn-sm btn-disabled" aria-hidden="true">…</span>
        <span v-else-if="number === page" class="btn btn-sm btn-active" aria-current="page">{{ number }}</span>
        <RouterLink v-else class="btn btn-sm" :to="pageLink(number)" :aria-label="`Page ${number}`">{{
          number
        }}</RouterLink>
      </li>
      <li class="join-item">
        <RouterLink v-if="page < pages" class="btn btn-sm" :to="pageLink(page + 1)" aria-label="Page suivante"
          >»</RouterLink
        >
        <span v-else class="btn btn-sm btn-disabled" aria-hidden="true">»</span>
      </li>
    </ul>
  </nav>
</template>
