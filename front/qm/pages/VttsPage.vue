<script setup lang="ts">
/** The virtual tabletops (`/vtts/`). Public. */
import { apiGet } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";

import IconGrid from "../components/IconGrid.vue";
import StaleToast from "../components/StaleToast.vue";

const { data: vtts, state, stale, load } = useResource(() => apiGet("/vtts/"), { key: () => "vtts" });
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-desktop" aria-hidden="true"></i> Virtual TableTops
  </h1>
  <LoadStatus :state="state" :retry="load" :skeleton="vtts ? undefined : 'grid'" loading="Chargement des VTTs…" failed="Impossible de charger les VTTs." />
  <IconGrid v-if="vtts" :items="vtts" />
  <StaleToast :stale="stale" />
</template>
