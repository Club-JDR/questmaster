<script setup lang="ts">
/**
 * A text written in QuestMaster's admin, rendered and sanitized by the API.
 * Its box does not count in the layout (`.texte-edite`): its paragraphs take
 * the place, gap and style of the block they are in.
 */
defineProps<{ html: string }>();
const followLink = useProseLinks();
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -- sanitized by the API -->
  <div class="texte-edite" @click="followLink" v-html="html" />
</template>
