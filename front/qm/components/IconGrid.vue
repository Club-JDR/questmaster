<script setup lang="ts">
/** A grid of icon cards sorted by name (systems, VTTs), each optionally a link. */
import { computed } from "vue";
import { RouterLink } from "vue-router";

interface Item {
  id: number;
  name: string;
  icon?: string | null;
}

const props = defineProps<{
  items: Item[];
  /** The item's page, when it has one. */
  linkTo?: (item: Item) => string;
}>();

const sorted = computed(() => [...props.items].sort((a, b) => a.name.localeCompare(b.name, "fr")));
</script>

<template>
  <ul class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4 mt-4">
    <li v-for="item in sorted" :key="item.id">
      <component
        :is="linkTo ? RouterLink : 'div'"
        :to="linkTo ? linkTo(item) : undefined"
        class="card bg-base-100 shadow text-center h-full"
        :class="{ 'hover:shadow-md transition-shadow no-underline text-inherit': linkTo }"
      >
        <div class="card-body items-center gap-3 p-4">
          <div class="h-16 flex items-center justify-center">
            <img
              v-if="item.icon"
              :src="item.icon"
              alt=""
              class="max-h-full max-w-full object-contain"
            />
            <i v-else class="ph ph-dice-five text-3xl" aria-hidden="true"></i>
          </div>
          <h2 class="card-title text-sm font-bold">{{ item.name }}</h2>
        </div>
      </component>
    </li>
  </ul>
</template>
