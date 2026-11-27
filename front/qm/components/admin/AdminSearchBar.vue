<script setup lang="ts">
/**
 * An admin list's search (the shared search field), kept whole in `?q=`: free
 * text, and the list's `clé:valeur` filters when it declares some
 * (`admin/search.ts` reads them back).
 */
import { computed } from "vue";

import SmartSearch, { type QuickQuery } from "@shared/components/SmartSearch.vue";
import type { SearchSchema } from "@shared/search/query";

import { useListQuery } from "../../admin/lists";

const props = defineProps<{ placeholder: string; schema?: SearchSchema; quick?: QuickQuery[] }>();

const { search, setSearch } = useListQuery();
const TEXT_ONLY: SearchSchema = { fields: [], text: "les lignes de la liste" };
const schema = computed(() => props.schema ?? TEXT_ONLY);
</script>

<template>
  <SmartSearch
    input-id="admin-search"
    label="Rechercher dans la liste"
    :placeholder="placeholder"
    :schema="schema"
    :query="search"
    :quick="quick"
    @search="(_, query) => setSearch(query)"
  />
</template>
