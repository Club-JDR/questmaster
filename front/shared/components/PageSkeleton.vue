<script setup lang="ts">
/**
 * The shape of what is loading, at about its size. Hidden from assistive tech (the
 * loading message is theirs) and, at first, from sight: a fast answer never blinks,
 * and what follows does not move (`skeleton-page` in main.css).
 */
import type { SkeletonKind } from "./skeleton";

defineProps<{ kind: SkeletonKind }>();
</script>

<template>
  <div class="skeleton-page" aria-hidden="true">
    <!-- A grid of icon cards (systems, VTTs, badges, media). -->
    <div
      v-if="kind === 'grid'"
      class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4 mt-4"
    >
      <div v-for="index in 10" :key="index" class="card bg-base-100 shadow">
        <div class="card-body items-center gap-3 p-4">
          <div class="skeleton w-16 h-16 rounded-full"></div>
          <div class="skeleton h-4 w-2/3"></div>
        </div>
      </div>
    </div>

    <div v-else-if="kind === 'table'" class="card bg-base-100 shadow-md">
      <div class="p-4 space-y-4">
        <div class="skeleton h-4 w-1/3"></div>
        <div v-for="index in 8" :key="index" class="flex gap-4">
          <div class="skeleton h-5 w-12 shrink-0"></div>
          <div class="skeleton h-5 flex-1"></div>
          <div class="skeleton h-5 w-16 shrink-0"></div>
        </div>
      </div>
    </div>

    <!-- Two columns of rankings. -->
    <div v-else-if="kind === 'boards'" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div v-for="board in 4" :key="board" class="card bg-base-100 shadow-md">
        <div class="p-4 space-y-3">
          <div class="skeleton h-5 w-1/2"></div>
          <div v-for="index in 6" :key="index" class="skeleton h-5 w-full"></div>
        </div>
      </div>
    </div>

    <div v-else-if="kind === 'form'" class="card bg-base-100 shadow-md max-w-3xl">
      <div class="p-4 space-y-4">
        <div v-for="index in 5" :key="index" class="space-y-2">
          <div class="skeleton h-4 w-32"></div>
          <div class="skeleton h-10 w-full"></div>
        </div>
        <div class="skeleton h-10 w-40"></div>
      </div>
    </div>

    <!-- A card with a title and text (a system). -->
    <div v-else-if="kind === 'card'" class="card bg-base-100 shadow-md">
      <div class="p-4 sm:p-6 space-y-4">
        <div class="flex items-center gap-4">
          <div class="skeleton w-16 h-16 rounded-full shrink-0"></div>
          <div class="skeleton h-7 w-1/2"></div>
        </div>
        <div v-for="index in 4" :key="index" class="skeleton h-4 w-full"></div>
      </div>
    </div>

    <div v-else-if="kind === 'stats'" class="space-y-6">
      <div class="flex flex-wrap justify-center gap-3">
        <div v-for="index in 6" :key="index" class="skeleton w-32 h-28"></div>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div v-for="index in 4" :key="index" class="skeleton h-56"></div>
      </div>
    </div>

    <!-- The game page: banner, then the announcement and its side column. -->
    <div v-else-if="kind === 'game'" class="space-y-4">
      <div class="skeleton h-64 w-full"></div>
      <div class="flex flex-col lg:flex-row gap-4">
        <div class="flex-1 card bg-base-100 shadow-md">
          <div class="p-4 space-y-4">
            <div v-for="index in 8" :key="index" class="skeleton h-4 w-full"></div>
          </div>
        </div>
        <div class="w-full lg:w-72 xl:w-80 shrink-0 space-y-4">
          <div class="skeleton h-56 w-full"></div>
          <div class="skeleton h-10 w-full"></div>
        </div>
      </div>
    </div>

    <div v-else class="space-y-3">
      <div v-for="index in 4" :key="index" class="skeleton h-4 w-full"></div>
    </div>
  </div>
</template>
