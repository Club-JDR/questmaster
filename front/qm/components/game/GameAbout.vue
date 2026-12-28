<script setup lang="ts">
/** The game's description, extra information, then restriction · ambience · classification. */
import { computed } from "vue";

import EmptyState from "@shared/components/EmptyState.vue";

import {
  AMBIENCES,
  CLASSIFICATION_COLUMNS,
  RESTRICTIONS,
  type GamePage,
} from "../../gameDetails";

const props = defineProps<{ game: GamePage }>();

const TAG_LENGTH = 20;

const restriction = computed(() => RESTRICTIONS[props.game.restriction]);
const tags = computed(() =>
  (props.game.restriction_tags ?? "")
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean)
    .map((tag) => (tag.length > TAG_LENGTH ? `${tag.slice(0, TAG_LENGTH - 3)}...` : tag)),
);
const ambiences = computed(() =>
  (props.game.ambience ?? []).flatMap((key) => {
    const ambience = AMBIENCES[key];
    return ambience ? [ambience] : [];
  }),
);
const classification = computed(() => props.game.classification ?? {});
const columns = computed(() =>
  CLASSIFICATION_COLUMNS.map((column) =>
    column.filter(([key]) => key in classification.value),
  ),
);
const hasClassification = computed(() => Object.keys(classification.value).length > 0);
</script>

<template>
  <div class="card bg-base-100 overflow-hidden">
    <div class="card-body p-4">
      <h2 class="sr-only">Description</h2>
      <!-- Sanitized server-side (core/web/markdown.py). -->
      <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
      <div
        v-if="game.description_html"
        class="prose prose-sm max-w-none leading-relaxed"
        v-html="game.description_html"
      ></div>
      <!-- eslint-enable vue/no-v-html -->
      <EmptyState v-else section text="Aucune description." />
      <details v-if="game.complement_html" class="mt-3" open>
        <summary class="text-sm font-semibold text-base-content/70 cursor-pointer">
          <i class="ph ph-info" aria-hidden="true"></i> Informations complémentaires
        </summary>
        <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
        <div
          class="prose prose-sm max-w-none text-base-content/70 mt-2 leading-relaxed"
          v-html="game.complement_html"
        ></div>
        <!-- eslint-enable vue/no-v-html -->
      </details>
    </div>

    <div class="bg-base-200/60 border-t border-base-200 px-4 py-3 space-y-3 text-xs">
      <div class="grid grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <span class="text-[0.6rem] uppercase tracking-wider text-base-content/70">Restriction</span>
          <div class="flex flex-wrap items-center gap-1">
            <span class="badge gap-1 font-semibold badge-md" :class="restriction.classes">
              <i class="ph" :class="restriction.icon" aria-hidden="true"></i>
              {{ restriction.label }}
            </span>
            <span v-for="tag in tags" :key="tag" class="badge badge-sm">{{ tag }}</span>
          </div>
        </div>

        <div v-if="ambiences.length" class="flex flex-col gap-1">
          <span class="text-[0.6rem] uppercase tracking-wider text-base-content/70">Ambiance</span>
          <div class="flex flex-wrap gap-1">
            <span v-for="ambience in ambiences" :key="ambience.label" class="badge badge-md gap-1">
              <i class="ph" :class="ambience.icon" aria-hidden="true"></i> {{ ambience.label }}
            </span>
          </div>
        </div>
      </div>

      <div v-if="hasClassification" class="flex flex-col gap-1.5">
        <span class="text-[0.6rem] uppercase tracking-wider text-base-content/70"
          >Classification</span
        >
        <div class="grid grid-cols-2 gap-x-4 gap-y-1.5">
          <div v-for="(column, index) in columns" :key="index" class="flex flex-col gap-1.5">
            <div v-for="[key, label] in column" :key="key" class="flex items-center gap-2">
              <span :id="`classification-${key}`" class="text-base-content/70 w-20 shrink-0">{{
                label
              }}</span>
              <progress
                class="progress progress-primary flex-1"
                :value="classification[key]"
                max="2"
                :aria-labelledby="`classification-${key}`"
                :aria-valuetext="`${classification[key]} sur 2`"
              ></progress>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
