<script setup lang="ts">
/**
 * The shape of what is loading, at its size: the same blocks, spacing and text
 * sizes as the loaded page, so nothing moves when it comes (bars sit on real line
 * boxes). Drawn by `LoadStatus` in its `skeleton-page` wrapper (hidden from
 * assistive tech and, for 150 ms, from sight).
 */
import SkeletonForm from "./SkeletonForm.vue";
import SkeletonTable from "./SkeletonTable.vue";
import type { SkeletonKind } from "./skeleton";

defineProps<{ kind: SkeletonKind }>();
</script>

<template>
  <div>
    <!-- A grid of icon cards (IconGrid.vue: systems, VTTs). -->
    <div v-if="kind === 'grid'" class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4 mt-4">
      <div v-for="index in 10" :key="index" class="card bg-base-100">
        <div class="card-body items-center gap-3 p-4">
          <div class="skeleton w-16 h-16 rounded-full"></div>
          <div class="card-title text-sm w-full justify-center">
            <span class="skeleton inline-block align-middle h-4 w-2/3"></span>
          </div>
        </div>
      </div>
    </div>

    <!-- An admin list's table (the search bar above it is already there). -->
    <SkeletonTable v-else-if="kind === 'table'" />

    <!-- The leaderboard: two columns of two top-10 tables (LeaderboardTable.vue). -->
    <div v-else-if="kind === 'boards'" class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div v-for="column in 2" :key="column" class="space-y-6">
        <div v-for="board in 2" :key="board" class="card bg-base-100">
          <div class="card-body">
            <div class="card-title justify-center w-full">
              <span class="skeleton inline-block align-middle h-5 w-52 max-w-full"></span>
            </div>
            <SkeletonTable bare small :rows="10" :columns="3" :actions="false" />
          </div>
        </div>
      </div>
    </div>

    <!-- An admin edit card. -->
    <SkeletonForm v-else-if="kind === 'form'" />

    <!-- A system's page (SystemPage.vue): its card, the interest card, three lists. -->
    <div v-else-if="kind === 'card'" class="space-y-4">
      <div class="card bg-base-100">
        <div class="card-body p-4 sm:p-6">
          <div class="flex items-center gap-4">
            <div class="skeleton w-16 h-16 rounded-full shrink-0"></div>
            <div class="flex-1 min-w-0">
              <div class="text-2xl"><span class="skeleton inline-block align-middle h-7 w-1/2"></span></div>
              <div class="text-sm"><span class="skeleton inline-block align-middle h-4 w-60 max-w-full"></span></div>
            </div>
          </div>
          <div class="text-sm mt-4"><span class="skeleton inline-block align-middle h-4 w-3/4"></span></div>
        </div>
      </div>
      <div class="card bg-base-100">
        <div class="card-body p-4 sm:p-6">
          <div class="card-title text-sm"><span class="skeleton inline-block align-middle h-4 w-32"></span></div>
          <!-- One line, three on a phone. -->
          <div class="text-xs -mt-1">
            <span v-for="index in 2" :key="index" class="sm:hidden">
              <span class="skeleton inline-block align-middle h-3 w-full"></span><br />
            </span>
            <span class="skeleton inline-block align-middle h-3 w-full"></span>
          </div>
          <div class="flex flex-wrap gap-2 mt-2">
            <div class="skeleton h-8 w-44"></div>
          </div>
        </div>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div v-for="index in 3" :key="index" class="card bg-base-100">
          <div class="card-body p-4">
            <div class="card-title text-sm"><span class="skeleton inline-block align-middle h-4 w-36"></span></div>
            <div class="text-sm mt-2"><span class="skeleton inline-block align-middle h-4 w-28"></span></div>
          </div>
        </div>
      </div>
    </div>

    <!-- The statistics page (StatsPage.vue), below its period switch. -->
    <div v-else-if="kind === 'stats'">
      <p class="text-center text-sm mb-4">
        <span class="skeleton inline-block align-middle h-4 w-72 max-w-full"></span>
      </p>
      <div class="flex flex-wrap justify-center gap-3 mb-2">
        <div v-for="index in 7" :key="index" class="skeleton w-32 h-35.5"></div>
      </div>
      <div class="mb-6"></div>
      <div class="flex justify-center mb-4"><div class="skeleton h-8 w-48"></div></div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <div v-for="index in 3" :key="index" class="skeleton h-48 md:h-67"></div>
      </div>
      <!-- The top 10, then the period's sessions: their counts, the games' lists. -->
      <div class="skeleton h-47 mb-6"></div>
      <p class="text-center text-lg mb-4"><span class="skeleton inline-block align-middle h-5 w-56"></span></p>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <div v-for="index in 3" :key="index" class="skeleton h-33"></div>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        <div v-for="index in 2" :key="index" class="skeleton h-43"></div>
      </div>
    </div>

    <!-- The game page (GamePage.vue): the hero, then the announcement and its side column. -->
    <div v-else-if="kind === 'game'">
      <div class="skeleton rounded-2xl mt-4 mb-4 h-70 sm:h-77 md:h-86"></div>
      <!-- The auto-refresh switch's row (AutoRefreshSwitch.vue in its mb-4). -->
      <div class="h-7"></div>
      <div class="flex flex-col lg:flex-row gap-4">
        <div class="flex-1 min-w-0 space-y-4">
          <div class="card bg-base-100 min-h-30">
            <div class="card-body p-4 space-y-2">
              <div v-for="index in 3" :key="index" class="text-sm">
                <span class="skeleton inline-block align-middle h-4" :class="index === 3 ? 'w-2/3' : 'w-full'"></span>
              </div>
            </div>
          </div>
          <div class="card bg-base-100 h-57">
            <div class="card-body p-4 space-y-3">
              <div class="skeleton h-5 w-32"></div>
              <div v-for="index in 2" :key="index" class="skeleton h-12 w-full"></div>
            </div>
          </div>
        </div>
        <div class="w-full lg:w-72 xl:w-80 shrink-0 space-y-4">
          <div class="card bg-base-100 h-94">
            <div class="card-body p-4 items-center space-y-2">
              <div class="skeleton h-9 w-16"></div>
              <div class="skeleton h-4 w-24"></div>
              <div class="flex gap-3 pt-4">
                <div v-for="index in 4" :key="index" class="skeleton w-10 h-10 rounded-full"></div>
              </div>
            </div>
          </div>
          <!-- GameActions: a member's buttons. -->
          <div class="space-y-2">
            <div v-for="index in 4" :key="index" class="skeleton h-10 w-full"></div>
          </div>
        </div>
      </div>
    </div>

    <div v-else class="space-y-3">
      <div v-for="index in 4" :key="index" class="skeleton h-4 w-full"></div>
    </div>
  </div>
</template>
