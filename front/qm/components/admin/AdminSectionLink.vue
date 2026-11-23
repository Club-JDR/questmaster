<script setup lang="ts">
/** A link to an admin section, marked when it is the current one. */
defineProps<{ href: string; current?: boolean }>();
</script>

<template>
  <RouterLink
    :to="href"
    :class="{ 'menu-active': current }"
    :aria-current="current ? 'page' : undefined"
    ><slot></slot
  ></RouterLink>
</template>
