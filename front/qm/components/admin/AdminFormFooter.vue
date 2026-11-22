<script setup lang="ts">
/** An admin form's end: why the save was refused, then "Annuler" (back to the list) and the submit button. */
withDefaults(defineProps<{ error: string | null; busy: boolean; cancel: string; submit?: string }>(), {
  submit: "Enregistrer",
});
</script>

<template>
  <div aria-live="polite">
    <div v-if="error" class="alert alert-error text-sm">
      <i class="ph ph-x-circle" aria-hidden="true"></i><span>{{ error }}</span>
    </div>
  </div>
  <div class="flex justify-end gap-2 pt-2">
    <RouterLink :to="cancel" class="btn btn-ghost">Annuler</RouterLink>
    <button type="submit" class="btn btn-primary" :disabled="busy">{{ submit }}</button>
  </div>
</template>
