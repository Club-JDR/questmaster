<script setup lang="ts">
/** An admin list's text search (the shared search field, no filters), kept in `?q=`. */
import SmartSearch from "@shared/components/SmartSearch.vue";

import { useListQuery } from "../../admin/lists";

defineProps<{ placeholder: string }>();

const { search, setSearch } = useListQuery();
const SCHEMA = { fields: [], text: "les lignes de la liste" };
</script>

<template>
  <SmartSearch
    input-id="admin-search"
    label="Rechercher dans la liste"
    :placeholder="placeholder"
    :schema="SCHEMA"
    :query="search"
    @search="(_, query) => setSearch(query)"
  />
</template>
