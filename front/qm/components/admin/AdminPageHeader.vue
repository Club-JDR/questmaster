<script setup lang="ts">
/**
 * An admin page's title row (`ui.header`): the title, then the « Aide » link to the
 * admins' guide article on its section (`help` in sections.json) and its actions in the slot.
 * A page with a guided tour shows « Aide » beside « Visite guidée » instead (`pageHelp.ts`).
 */
import { computed, inject } from "vue";
import { useRoute } from "vue-router";

import PageHelpLink from "@shared/components/PageHelpLink.vue";
import { PAGE_HELP } from "@shared/pageHelp";

import { helpOf } from "../../admin/sections";

defineProps<{ title: string; icon: string }>();

const route = useRoute();
const pageHelp = inject(PAGE_HELP, null);
const help = computed(() => (pageHelp?.tours.value ? null : helpOf(route.path)));
</script>

<template>
  <div class="flex items-center justify-between mb-4 gap-2 flex-wrap">
    <h1 class="text-2xl font-black flex items-center gap-2">
      <i class="ph" :class="icon" aria-hidden="true"></i> {{ title }}
    </h1>
    <div v-if="$slots.default || help" class="flex items-center gap-2 flex-wrap">
      <PageHelpLink v-if="help" :to="help" />
      <slot></slot>
    </div>
  </div>
</template>
