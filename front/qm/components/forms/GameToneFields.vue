<script setup lang="ts">
/** Restriction and themes, classification, ambience. */
import { CLASSIFICATION_AXES, CLASSIFICATION_LEVELS, RESTRICTION_OPTIONS, type GameFormValues } from "../../gameForm";
import AmbienceToggles from "./AmbienceToggles.vue";

const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
</script>

<template>
  <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
    <div class="card bg-base-100 shadow-md" data-tour="post-restriction">
      <div class="card-body p-4 space-y-3">
        <fieldset>
          <legend :class="LABEL">Avertissement</legend>
          <div class="join">
            <label v-for="option in RESTRICTION_OPTIONS" :key="option.value" class="join-item btn btn-sm" :class="option.classes">
              <input v-model="values.restriction" type="radio" name="restriction" :value="option.value" class="sr-only" />
              <i class="ph" :class="option.icon" aria-hidden="true"></i> {{ option.label }}
            </label>
          </div>
        </fieldset>
        <div class="flex flex-col gap-1">
          <label for="restriction_tags" :class="LABEL">
            Thèmes <span class="font-normal text-xs text-base-content/70">(séparés par des virgules)</span>
          </label>
          <input
            id="restriction_tags"
            v-model="values.restrictionTags"
            type="text"
            name="restriction_tags"
            class="input input-bordered input-sm w-full"
            placeholder="violence, horreur, ..."
          />
        </div>
      </div>
    </div>

    <div class="card bg-base-100 shadow-md" data-tour="post-classification">
      <div class="card-body p-4">
        <fieldset>
          <legend :class="LABEL">Classification</legend>
          <div class="space-y-3 mt-1">
            <div v-for="[axis, label] in CLASSIFICATION_AXES" :key="axis">
              <div class="flex justify-between text-xs text-base-content/70 mb-0.5">
                <label :for="`class-${axis}`">{{ label }}</label>
                <span aria-hidden="true">{{ CLASSIFICATION_LEVELS[values.classification[axis]] }}</span>
              </div>
              <input
                :id="`class-${axis}`"
                v-model.number="values.classification[axis]"
                type="range"
                class="range range-primary range-xs w-full"
                :name="`class-${axis}`"
                min="0"
                max="2"
                step="1"
                :aria-valuetext="CLASSIFICATION_LEVELS[values.classification[axis]]"
              />
            </div>
          </div>
        </fieldset>
      </div>
    </div>

    <div class="card bg-base-100 shadow-md" data-tour="post-ambience">
      <div class="card-body p-4">
        <AmbienceToggles v-model="values.ambience" />
      </div>
    </div>
  </div>
</template>
