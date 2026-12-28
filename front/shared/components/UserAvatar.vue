<script setup lang="ts">
/**
 * A person's avatar (charte, « Avatars »), at one of three sizes: `sm` 24 px
 * (a row of a list, a task, an answer), `md` 32 px (a card, a roster's
 * viewers, a toast), `lg` 40 px (a roster's players, a letter, a profile's
 * list). Without a photo (an anonymous sender) a silhouette; with nobody
 * (`user` null: no one took the task) the dashed person of
 * Phosphor (`ph-user-circle-dashed`); among ringed avatars (a free seat), their
 * frame with the ring dashed. Its name is said beside
 * it, so the picture is decorative, unless `named` (alone: its name as text
 * alternative). The profile's header and the network's graph draw larger ones
 * of their own.
 */
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    user: { name: string; avatar?: string | null } | null;
    size?: "sm" | "md" | "lg";
    ring?: "primary" | "secondary";
    named?: boolean;
  }>(),
  { size: "md", ring: undefined, named: false },
);

const SIZES = { sm: "w-6 text-base", md: "w-8 text-xl", lg: "w-10 text-2xl" } as const;
const RINGS = {
  primary: "ring-2 ring-primary ring-offset-2 ring-offset-base-100",
  secondary: "ring-2 ring-secondary ring-offset-2 ring-offset-base-100",
} as const;
/** Nobody's icon fills the avatar's square: its font size is the avatar's width. */
const NOBODY = { sm: "w-6 text-[1.5rem]", md: "w-8 text-[2rem]", lg: "w-10 text-[2.5rem]" } as const;
/** Nobody among ringed avatars (a free seat): their frame, the ring dashed, a silhouette inside. */
const SEAT = "outline-2 outline-dashed outline-offset-2 outline-base-content/70";
const frame = computed(() => [SIZES[props.size], props.ring ? RINGS[props.ring] : ""]);
const name = computed(() => (props.user ? props.user.name : "Personne"));
</script>

<template>
  <span class="avatar shrink-0 align-middle" data-avatar>
    <span v-if="user?.avatar" class="block aspect-square overflow-hidden rounded-full" :class="frame">
      <img :src="user.avatar" :alt="named ? name : ''" />
    </span>
    <span
      v-else-if="user"
      class="grid aspect-square place-items-center overflow-hidden rounded-full bg-primary/15 text-primary"
      :class="frame"
    >
      <i class="ph-fill ph-user translate-y-[12%]" aria-hidden="true"></i>
      <span v-if="named" class="sr-only">{{ name }}</span>
    </span>
    <span
      v-else-if="ring"
      class="grid aspect-square place-items-center rounded-full text-base-content/70"
      :class="[SIZES[size], SEAT]"
    >
      <i class="ph ph-user" aria-hidden="true"></i>
      <span v-if="named" class="sr-only">{{ name }}</span>
    </span>
    <span v-else class="grid aspect-square place-items-center text-base-content/70" :class="NOBODY[size]">
      <i class="ph ph-user-circle-dashed leading-none" aria-hidden="true"></i>
      <span v-if="named" class="sr-only">{{ name }}</span>
    </span>
  </span>
</template>
