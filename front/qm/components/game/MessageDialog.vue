<script setup lang="ts">
/**
 * A message to send from the game page: the GM's
 * notification to the players (with a character counter up to Discord's limit).
 */
import { computed, ref, useId, watch } from "vue";

import ModalDialog from "@shared/components/ModalDialog.vue";
import { LABEL } from "@shared/forms";

const props = defineProps<{
  title: string;
  icon: string;
  iconClass: string;
  label: string;
  placeholder: string;
  hint?: string;
  submitLabel: string;
  submitClass: string;
  /** Show a counter and stop at this length. */
  maxLength?: number;
  /** Added to the counter once the length is reached. */
  limitNote?: string;
  busy: boolean;
  error: string;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ submit: [message: string] }>();

const id = useId();
const message = ref("");
watch(open, (value) => {
  if (value) message.value = "";
});

const atLimit = computed(() => !!props.maxLength && message.value.length >= props.maxLength);
const counter = computed(() => {
  if (!props.maxLength) return "";
  const count = `${message.value.length} / ${props.maxLength} caractères`;
  if (!atLimit.value) return count;
  return props.limitNote ? `${count} — limite atteinte, ${props.limitNote}` : `${count} — limite atteinte`;
});
</script>

<template>
  <ModalDialog v-model:open="open" :title="title" :icon="icon" :icon-class="iconClass">
    <form class="mt-4" @submit.prevent="emit('submit', message)">
      <label class="form-control" :for="id">
        <span :class="LABEL">{{ label }}</span>
      </label>
      <textarea
        :id="id"
        v-model="message"
        class="textarea textarea-bordered w-full h-28"
        :class="{ 'textarea-error': atLimit }"
        :placeholder="placeholder"
        :maxlength="maxLength"
        :aria-describedby="maxLength ? `${id}-count` : undefined"
        required
      ></textarea>
      <p
        v-if="maxLength"
        :id="`${id}-count`"
        class="text-xs mt-1"
        :class="atLimit ? 'text-error-accent font-semibold' : 'text-base-content/70'"
        aria-live="polite"
      >
        {{ counter }}
      </p>
      <p v-if="hint" class="text-xs text-base-content/70 mt-2">{{ hint }}</p>
      <p v-if="error" role="alert" class="text-sm text-error-accent mt-3">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn" :class="submitClass" :disabled="busy">
          {{ submitLabel }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
