<script setup lang="ts">
/** Any URL the router does not know: the static container serves the app for every path. */
import ErrorState from "@shared/components/ErrorState.vue";
import { RouterLink } from "vue-router";
</script>

<template>
  <ErrorState kind="not-found">
    <template #actions>
      <RouterLink to="/annonces/" class="btn btn-primary">
        <i class="ph-bold ph-scroll" aria-hidden="true"></i> Voir les annonces
      </RouterLink>
      <RouterLink to="/" class="btn btn-ghost">
        <i class="ph-bold ph-house" aria-hidden="true"></i> Revenir à l'accueil
      </RouterLink>
    </template>
  </ErrorState>
</template>
