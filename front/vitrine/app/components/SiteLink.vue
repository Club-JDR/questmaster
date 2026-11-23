<script setup lang="ts">
/**
 * An in-site link, navigated by the router, that is marked as the current
 * page only when told so: router links would mark "/#club" current on the
 * home page, where it only points to a section. Attributes (class…) go on the <a>.
 */
defineOptions({ inheritAttrs: false });
defineProps<{ to: string; current?: boolean }>();
</script>

<template>
  <NuxtLink v-slot="{ href, navigate }" :to="to" custom>
    <a
      v-bind="$attrs"
      :href="href ?? undefined"
      :aria-current="current ? 'page' : undefined"
      @click="navigate"
      ><slot
    /></a>
  </NuxtLink>
</template>
