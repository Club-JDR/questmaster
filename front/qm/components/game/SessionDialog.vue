<script setup lang="ts">
/** Schedule or reschedule a session: start and end, Europe/Paris wall-clock time. */
import { ref, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";

const props = defineProps<{
  title: string;
  icon: string;
  /** Shown under the title, e.g. the current dates of the edited session. */
  subtitle?: string;
  submitLabel: string;
  start: string;
  end: string;
  busy: boolean;
  error: string;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ submit: [dates: { start: string; end: string }] }>();

const start = ref(props.start);
const end = ref(props.end);
watch(open, (value) => {
  if (value) {
    start.value = props.start;
    end.value = props.end;
  }
});
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="icon">
    <p v-if="subtitle" class="text-sm text-base-content/70">{{ subtitle }}</p>
    <form class="mt-4" @submit.prevent="emit('submit', { start, end })">
      <div class="flex flex-col sm:flex-row gap-3">
        <label class="form-control flex-1">
          <span class="label"><span class="label-text">Début</span></span>
          <input v-model="start" type="datetime-local" class="input input-bordered w-full" required />
        </label>
        <label class="form-control flex-1">
          <span class="label"><span class="label-text">Fin</span></span>
          <input v-model="end" type="datetime-local" class="input input-bordered w-full" required />
        </label>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error-accent mt-3">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ submitLabel }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
