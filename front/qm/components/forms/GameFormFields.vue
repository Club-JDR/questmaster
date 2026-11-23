<script setup lang="ts">
/** The game form's fields (the left column), block by block; the game page edits them in place. */
import { ref } from "vue";

import type { Schemas } from "@shared/api/client";

import type { GameFormValues } from "../../gameForm";
import GameBasicsFields from "./GameBasicsFields.vue";
import GamePartyFields from "./GamePartyFields.vue";
import GameScheduleFields from "./GameScheduleFields.vue";
import GameTextFields from "./GameTextFields.vue";
import GameToneFields from "./GameToneFields.vue";

defineProps<{
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** Special events offered as a type (the active ones, and the game's own). */
  events: Schemas["SpecialEvent"][];
  /** Editing a published game: event locked. */
  published: boolean;
  /** Show the empty-description error. */
  descriptionInvalid: boolean;
}>();
const values = defineModel<GameFormValues>({ required: true });

const CARD =
  "card bg-base-100 shadow-md lg:row-span-4 lg:grid lg:[grid-template-rows:subgrid] p-4 space-y-3 lg:space-y-0 lg:items-start";

const texts = ref<InstanceType<typeof GameTextFields> | null>(null);

defineExpose({ focusDescription: () => texts.value?.focusDescription() });
</script>

<template>
  <div class="flex-1 min-w-0 space-y-4">
    <!-- Three cards on a shared 4-row subgrid, so their fields line up on large screens. -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-x-4 gap-y-3">
      <GameBasicsFields
        v-model="values"
        :class="CARD"
        data-tour="post-basics"
        :systems="systems"
        :vtts="vtts"
        :events="events"
        :published="published"
      />
      <GameScheduleFields v-model="values" :class="CARD" data-tour="post-schedule" />
      <GamePartyFields v-model="values" :class="CARD" data-tour="post-players" />
    </div>
    <GameTextFields ref="texts" v-model="values" :description-invalid="descriptionInvalid" />
    <GameToneFields v-model="values" />
  </div>
</template>
