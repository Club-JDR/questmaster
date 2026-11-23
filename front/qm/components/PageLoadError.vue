<script setup lang="ts">
/**
 * Shown in place of a page whose code could not be loaded (network failure, or
 * a tab opened before a deploy asking for a bundle that is gone).
 */
import illustration from "../assets/server-error.svg";

defineProps<{ target: string }>();
</script>

<template>
  <div role="alert" class="text-center">
    <h1 class="font-black text-2xl my-4">Une erreur s'est produite</h1>
    <p>Cette page n'a pas pu être chargée.</p>
    <img :src="illustration" alt="" width="560" height="250" class="w-full max-w-2xl h-auto mx-auto my-4" />
    <!-- A plain link: a full load also fetches the current version of the app. -->
    <a :href="target" class="btn btn-primary">Recharger la page</a>
  </div>
</template>
