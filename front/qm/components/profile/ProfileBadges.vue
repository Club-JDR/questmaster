<script setup lang="ts">
/** A profile's badges: icon, name and how many times each was earned. */
import { computed } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";

const props = defineProps<{ badges: Schemas["UserBadge"][]; own: boolean }>();
const total = computed(() => props.badges.reduce((sum, badge) => sum + badge.quantity, 0));
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-badges">
    <div class="card-body p-4 sm:p-6">
      <div class="flex flex-wrap items-baseline gap-3">
        <h2 id="profile-badges" class="card-title text-xl font-black">
          <i class="ph ph-trophy text-primary" aria-hidden="true"></i> Badges
        </h2>
        <p class="text-sm text-base-content/70">{{ total }} au total</p>
      </div>
      <ul v-if="badges.length" class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3 mt-2">
        <li v-for="badge in badges" :key="badge.name" class="rounded-box bg-base-200 text-center p-3">
          <img :src="badge.icon" class="w-16 h-16 object-contain mx-auto" alt="" />
          <h3 class="font-semibold text-sm mt-2">{{ badge.name }}</h3>
          <span class="badge badge-ghost badge-sm"
            ><span class="sr-only">obtenu </span>×{{ badge.quantity }}<span class="sr-only"> fois</span></span
          >
        </li>
      </ul>
      <EmptyState v-else icon="ph-trophy" text="Aucun badge pour l'instant." />
      <p class="text-right mt-2">
        <RouterLink to="/badges/classement/" class="link link-primary text-sm">
          Classement des badges <i class="ph ph-arrow-right" aria-hidden="true"></i>
        </RouterLink>
      </p>
    </div>
  </section>
</template>
