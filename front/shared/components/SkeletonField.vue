<script setup lang="ts">
/**
 * One form field loading, at the loaded field's height: the label's line, then
 * the control. Built from the same text sizes, so a bar sits on a real line box.
 */
import type { SkeletonFieldShape } from "./skeleton";

withDefaults(defineProps<{ shape?: SkeletonFieldShape }>(), { shape: "input" });

/** The control's height: an input or select, a 4-row textarea, the Markdown editor with its toolbar. */
const HEIGHTS: Record<SkeletonFieldShape, string> = {
  input: "h-10",
  picker: "h-10",
  textarea: "h-25",
  editor: "h-56",
  toggle: "",
};
</script>

<template>
  <!-- A toggle or a checkbox and its text, on one line. -->
  <div v-if="shape === 'toggle'" class="flex items-center gap-2 text-sm">
    <span class="skeleton h-5 w-9 rounded-full shrink-0"></span>
    <span class="skeleton inline-block align-middle h-4 w-48 max-w-full"></span>
  </div>
  <div v-else class="flex flex-col gap-1">
    <span class="block text-sm mb-0.5"><span class="skeleton inline-block align-middle h-4 w-32"></span></span>
    <div class="skeleton w-full" :class="HEIGHTS[shape]"></div>
    <!-- The media picker's link under its list. -->
    <span v-if="shape === 'picker'" class="block text-xs">
      <span class="skeleton inline-block align-middle h-3 w-64 max-w-full"></span>
    </span>
  </div>
</template>
