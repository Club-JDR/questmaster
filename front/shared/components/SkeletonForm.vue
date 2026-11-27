<script setup lang="ts">
/**
 * An admin edit card loading: its fields, then the "Annuler" / "Enregistrer"
 * footer on the right, with the spacing `AdminFormFooter` leaves.
 */
import SkeletonField from "./SkeletonField.vue";
import type { SkeletonFieldShape } from "./skeleton";

withDefaults(
  defineProps<{
    /** The fields, in order ("input" unless said). */
    fields?: SkeletonFieldShape[];
    /** The page's card is not narrowed to `max-w-xl`. */
    wide?: boolean;
    /** The footer's buttons: both (an edit page), only the submit (a form on a list), none. */
    footer?: "both" | "submit" | "none";
  }>(),
  { fields: () => ["input", "input", "input", "input"], wide: false, footer: "both" },
);
</script>

<template>
  <div class="card bg-base-100" :class="{ 'max-w-xl': !wide }">
    <div class="card-body space-y-3">
      <slot name="title" />
      <SkeletonField v-for="(shape, index) in fields" :key="index" :shape="shape" />
      <template v-if="footer !== 'none'">
        <!-- AdminFormFooter's error region: empty, but spaced. -->
        <div v-if="footer === 'both'"></div>
        <div class="flex justify-end gap-2 pt-2">
          <div v-if="footer === 'both'" class="skeleton h-10 w-20"></div>
          <div class="skeleton h-10 w-28"></div>
        </div>
      </template>
    </div>
  </div>
</template>
