<script setup lang="ts">
/** An admin list's search (`ui.search_bar`), kept in `?q=`. */
import { ref, watch } from "vue";

import { useListQuery } from "../../admin/lists";

defineProps<{ placeholder: string }>();

const { search, setSearch } = useListQuery();
const text = ref(search.value);
watch(search, (value) => (text.value = value));
</script>

<template>
  <form role="search" class="flex items-center gap-2 mb-4 flex-wrap" @submit.prevent="setSearch(text)">
    <label class="input input-bordered input-sm flex items-center gap-2 grow max-w-xs">
      <i class="ph ph-magnifying-glass opacity-60" aria-hidden="true"></i>
      <input v-model="text" type="search" :placeholder="placeholder" class="grow" :aria-label="placeholder" />
    </label>
    <button type="submit" class="btn btn-sm btn-primary">Rechercher</button>
    <button v-if="search" type="button" class="btn btn-sm btn-ghost" @click="setSearch('')">Réinitialiser</button>
  </form>
</template>
