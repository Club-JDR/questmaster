<script setup lang="ts">
/**
 * A DaisyUI modal over the native `<dialog>` (as the Jinja pages use it): the
 * browser makes the rest of the page inert, moves focus in, closes on Escape
 * and gives focus back to the opener. Open it with `v-model:open`; the title
 * labels the dialog. Closing by Escape or the backdrop updates the model.
 */
import { onMounted, ref, useId, watch } from "vue";

withDefaults(
  defineProps<{
    title: string;
    /** Phosphor icon class shown before the title, e.g. "ph-plus-circle". */
    icon?: string;
    iconClass?: string;
    wide?: boolean;
  }>(),
  { icon: undefined, iconClass: "text-primary", wide: false },
);
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ closed: [] }>();

const dialog = ref<HTMLDialogElement | null>(null);
const titleId = useId();

function sync(value: boolean): void {
  const element = dialog.value;
  if (!element) return;
  // jsdom (tests) has no showModal: fall back to the attribute.
  if (value && !element.open) {
    if (typeof element.showModal === "function") element.showModal();
    else element.setAttribute("open", "");
  } else if (!value && element.open) {
    if (typeof element.close === "function") element.close();
    else element.removeAttribute("open");
  }
}

onMounted(() => sync(open.value));
watch(open, sync, { flush: "post" });

function onClose(): void {
  open.value = false;
  emit("closed");
}
</script>

<template>
  <dialog ref="dialog" class="modal" :aria-labelledby="titleId" @close="onClose">
    <div class="modal-box" :class="{ 'w-11/12 max-w-2xl': wide }">
      <h2 :id="titleId" class="text-lg font-bold flex items-center gap-2">
        <i v-if="icon" class="ph" :class="[icon, iconClass]" aria-hidden="true"></i>
        {{ title }}
      </h2>
      <slot></slot>
    </div>
    <form method="dialog" class="modal-backdrop">
      <button tabindex="-1" aria-label="Fermer"></button>
    </form>
  </dialog>
</template>
