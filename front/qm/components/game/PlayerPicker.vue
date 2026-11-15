<script setup lang="ts">
/** Avatars with a checkbox each, all checked to start with (the roster dialogs). */
import type { Schemas } from "@shared/api/client";

defineProps<{ players: Schemas["PublicUser"][]; idPrefix: string }>();
const checked = defineModel<string[]>({ required: true });
</script>

<template>
  <ul class="flex flex-wrap gap-4 justify-center mb-4">
    <li v-for="player in players" :key="player.id">
      <label class="flex flex-col items-center gap-1 cursor-pointer w-20" :for="`${idPrefix}-${player.id}`">
        <span class="avatar">
          <span class="w-12 rounded-full"><img :src="player.avatar" alt="" /></span>
        </span>
        <span class="text-xs truncate w-full text-center" :title="player.name">{{ player.name }}</span>
        <input
          :id="`${idPrefix}-${player.id}`"
          v-model="checked"
          class="checkbox checkbox-primary checkbox-sm"
          type="checkbox"
          :value="player.id"
        />
      </label>
    </li>
  </ul>
</template>
