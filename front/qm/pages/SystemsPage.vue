<script setup lang="ts">
/** The game systems (`/systemes/`), each linking to its page. Public. */
import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import IconGrid from "../components/IconGrid.vue";
import StaleToast from "../components/StaleToast.vue";

const { data: systems, state, stale, load } = useResource(() => apiGet("/systems/"), { key: () => "systems" });
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-cube" aria-hidden="true"></i> Systèmes
  </h1>
  <LoadStatus
    :state="state"
    :retry="load"
    :skeleton="systems ? undefined : 'grid'"
    loading="Chargement des systèmes…"
    failed="Impossible de charger les systèmes."
  />
  <IconGrid v-if="systems" :items="systems" :link-to="(system) => `/systemes/${system.id}/`" />
  <StaleToast :stale="stale" />
</template>
