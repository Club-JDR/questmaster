<script setup lang="ts">
/** The entries of one menu (desktop dropdown or mobile list). */
import type { Schemas } from "@shared/api/client";

import { frontConfig } from "@shared/config";

import { isAllowed, type NavEntry } from "../navigation";

defineProps<{ entries: NavEntry[]; user: Schemas["User"] | null; withIds?: boolean }>();

const config = frontConfig();
</script>

<template>
  <template v-for="(entry, index) in entries" :key="index">
    <li v-if="entry.kind === 'title'" class="menu-title">{{ entry.label }}</li>
    <li v-else-if="entry.kind === 'separator'" class="pointer-events-none" aria-hidden="true">
      <hr class="my-1 border-base-content/20" />
    </li>
    <li v-else-if="entry.kind === 'site'">
      <a :id="withIds ? entry.id : undefined" :href="`${config.siteUrl}/`"
        >{{ entry.label }} <i class="ph-bold ph-arrow-up-right" aria-hidden="true"></i
        ><span class="sr-only">(autre site)</span></a
      >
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
      <RouterLink v-else :id="withIds ? entry.id : undefined" :to="entry.href"
        ><i v-if="entry.icon" class="ph" :class="entry.icon" aria-hidden="true"></i
        >{{ entry.icon ? " " : "" }}{{ entry.label }}</RouterLink
      >
    </li>
  </template>
</template>
