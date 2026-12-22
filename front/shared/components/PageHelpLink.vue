<script setup lang="ts">
/** A page's « Aide »: its help article, in the title row or beside « Visite guidée » (`pageHelp.ts`). */
defineProps<{ to: string }>();
</script>

<template>
  <RouterLink :to="to" class="btn btn-ghost btn-sm gap-1" title="Ce que fait cette page et comment s'en servir" data-admin-help>
    <i class="ph ph-question" aria-hidden="true"></i> Aide
  </RouterLink>
</template>
