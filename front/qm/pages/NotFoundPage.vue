<script setup lang="ts">
/** Any URL the router does not know: the static container serves the app for every path. */
import { RouterLink } from "vue-router";

import illustration from "../assets/not-found.svg";
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">La page demandée n'a pas été trouvée</h1>
  <img :src="illustration" alt="" width="636" height="324" class="w-full max-w-2xl h-auto mx-auto my-8" />
  <p class="text-center">
    <RouterLink to="/annonces/" class="btn btn-primary">Voir les annonces</RouterLink>
  </p>
</template>
