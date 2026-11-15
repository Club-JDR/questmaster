<script setup lang="ts">
/** A link to an admin section: a router link once the section is on the front, a plain link to Jinja before. */
import { computed } from "vue";
import { useRouter } from "vue-router";

const props = defineProps<{ href: string; current?: boolean }>();

const router = useRouter();
const inApp = computed(() => router.resolve(props.href).matched.length > 0);
</script>

<template>
  <RouterLink
    v-if="inApp"
    :to="href"
    :class="{ 'menu-active': current }"
    :aria-current="current ? 'page' : undefined"
    ><slot></slot
  ></RouterLink>
  <a v-else :href="href"><slot></slot></a>
</template>
