<script setup lang="ts">
/**
 * A player's tier on the game's system as a disc: its own colour and its own icon
 * (WCAG 1.4.1), decorative: the tier's name is read from the text beside it.
 * `badge` rings it with the card's colour, over an avatar's corner.
 */
import { EXPERIENCE_TIERS, type ExperienceTier } from "../../gameDetails";

defineProps<{ tier: ExperienceTier; badge?: boolean }>();
</script>

<template>
  <span
    class="xp-tier inline-flex flex-none items-center justify-center rounded-full leading-none"
    :class="[EXPERIENCE_TIERS[tier].badge, badge ? 'size-5 text-[0.75rem] ring-2 ring-base-100' : 'size-3.5 text-[0.625rem]']"
    aria-hidden="true"
  >
    <i class="block leading-none" :class="EXPERIENCE_TIERS[tier].icon"></i>
  </span>
</template>
