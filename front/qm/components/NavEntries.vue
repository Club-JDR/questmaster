<script setup lang="ts">
/** The entries of one menu (desktop dropdown or mobile list). */
import { useRoute } from "vue-router";

import type { Schemas } from "@shared/api/client";

import { isAllowed, type NavEntry } from "../navigation";
import { frontPaths } from "../routes";

defineProps<{ entries: NavEntry[]; user: Schemas["User"] | null; withIds?: boolean }>();

const route = useRoute();
</script>

<template>
  <template v-for="(entry, index) in entries" :key="index">
    <li v-if="entry.kind === 'title'" class="menu-title">{{ entry.label }}</li>
    <li v-else-if="entry.kind === 'separator'" class="pointer-events-none" aria-hidden="true">
      <hr class="my-1 border-base-content/20" />
    </li>
    <li v-else>
      <a
        v-if="!isAllowed(entry, user)"
        :id="withIds ? entry.id : undefined"
        :href="entry.href"
        class="pointer-events-none opacity-50"
        aria-disabled="true"
        tabindex="-1"
        >{{ entry.label }}</a
      >
      <RouterLink
        v-else-if="frontPaths.has(entry.href)"
        :id="withIds ? entry.id : undefined"
        :to="entry.href"
        >{{ entry.label }}</RouterLink
      >
      <a
        v-else
        :id="withIds ? entry.id : undefined"
        :href="entry.href"
        :aria-current="route.path === entry.href ? 'page' : undefined"
        ><i v-if="entry.icon" class="ph" :class="entry.icon" aria-hidden="true"></i>
        {{ entry.label }}</a
      >
    </li>
  </template>
</template>
