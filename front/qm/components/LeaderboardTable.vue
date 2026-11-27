<script setup lang="ts">
/** One top-10 table. */
import { computed, useId } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";

import { memberPath } from "../members";

const SIZE = 10;

const props = withDefaults(
  defineProps<{
    title: string;
    entries: Schemas["LeaderboardEntry"][];
    accentClass: string;
    unitLabel?: string;
  }>(),
  { unitLabel: "Badges" },
);

const headingId = useId();
// Empty ranks are padded to keep the four tables aligned, as before.
const padding = computed(() =>
  Array.from({ length: Math.max(0, SIZE - props.entries.length) }, (_, i) => props.entries.length + i + 1),
);
</script>

<template>
  <div class="card bg-base-100">
    <div class="card-body">
      <h2 :id="headingId" class="card-title justify-center" :class="accentClass">
        <i class="ph ph-medal" aria-hidden="true"></i> {{ title }}
      </h2>
      <div class="overflow-x-auto">
        <table class="table table-sm table-zebra" :aria-labelledby="headingId">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Nom</th>
              <th scope="col">{{ unitLabel }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(entry, index) in entries" :key="entry.user.id">
              <td>{{ index + 1 }}</td>
              <td>
                <RouterLink :to="memberPath(entry.user.id)" class="link link-hover">{{ entry.user.name }}</RouterLink>
              </td>
              <td>{{ entry.count }}</td>
            </tr>
            <tr v-for="rank in padding" :key="`empty-${rank}`" class="text-base-content/70">
              <td>{{ rank }}</td>
              <td><span aria-hidden="true">—</span><span class="sr-only">Personne</span></td>
              <td><span aria-hidden="true">—</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
