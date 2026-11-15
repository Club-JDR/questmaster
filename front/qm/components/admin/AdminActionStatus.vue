<script setup lang="ts">
/** What the last admin action did (the Jinja flash), announced politely. */
import type { ActionStatus } from "../../admin/lists";

defineProps<{ status: ActionStatus | null }>();
</script>

<template>
  <div aria-live="polite">
    <div v-if="status" class="alert text-sm mb-4" :class="status.ok ? 'alert-success' : 'alert-error'">
      <i class="ph" :class="status.ok ? 'ph-check-circle' : 'ph-x-circle'" aria-hidden="true"></i>
      <span>{{ status.message }}</span>
    </div>
  </div>
</template>
