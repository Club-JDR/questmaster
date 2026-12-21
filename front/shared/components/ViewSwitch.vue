<script setup lang="ts" generic="K extends string">
/**
 * One choice among a few views of a page: the charte's view switch
 * (`/admin/charte/#composants`). Every such choice goes through it, never
 * daisyUI `tabs` nor a hand-made `join`.
 *
 * Items with `to`: the choice lives in the URL, so links in a `nav`, the
 * current one `aria-current="page"`. Items without: a local choice, so radios
 * in a `fieldset` (`v-model`), the arrows moving between them. The chosen item
 * is filled with the theme's primary; its look is in `assets/css/main.css`.
 */
import { computed, useId } from "vue";
import { RouterLink } from "vue-router";

import type { ViewSwitchItem } from "./viewSwitch";

const props = withDefaults(
  defineProps<{
    /** What is being chosen: the `nav`'s label or the `fieldset`'s legend. */
    label: string;
    items: ViewSwitchItem<K>[];
    /** 24 px items, for a dense card header only. */
    compact?: boolean;
    /** The links replace the history entry (a list's filter, not a new page). */
    replace?: boolean;
  }>(),
  { compact: false, replace: false },
);
const model = defineModel<K>({ required: true });
defineSlots<{ item?: (props: { item: ViewSwitchItem<K> }) => unknown }>();

const name = useId();
const linked = computed(() => props.items.every((item) => item.to !== undefined));
</script>

<template>
  <nav v-if="linked" :aria-label="label" class="view-switch" :class="{ 'view-switch-compact': compact }">
    <RouterLink
      v-for="item in items"
      :key="item.key"
      :to="item.to!"
      :replace="replace"
      class="view-switch-item"
      :aria-current="item.key === model ? 'page' : undefined"
    >
      <i v-if="item.icon" class="ph" :class="item.icon" aria-hidden="true"></i>
      <slot name="item" :item="item">{{ item.label }}</slot>
    </RouterLink>
  </nav>
  <fieldset v-else class="view-switch" :class="{ 'view-switch-compact': compact }">
    <legend class="sr-only">{{ label }}</legend>
    <label v-for="item in items" :key="item.key" class="view-switch-item">
      <input v-model="model" type="radio" class="sr-only" :name="name" :value="item.key" />
      <i v-if="item.icon" class="ph" :class="item.icon" aria-hidden="true"></i>
      <slot name="item" :item="item">{{ item.label }}</slot>
    </label>
  </fieldset>
</template>
