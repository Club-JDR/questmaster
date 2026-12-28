<script setup lang="ts">
/**
 * When the names of the pickers were read on Discord, and « Relire » (a channel or a
 * role created since): the scheduler reads them again within a minute. `typed: false`
 * for a picker without « Autre (saisir un ID) ».
 */
import { formatDate } from "@shared/format";

import type { DiscordDirectory } from "../../admin/discordDirectory";

withDefaults(defineProps<{ directory: DiscordDirectory | null; asking: boolean; failed: boolean; typed?: boolean }>(), {
  typed: true,
});
defineEmits<{ reread: [] }>();
</script>

<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-base-content/70" data-discord-directory>
    <output>
      <template v-if="asking">Lecture des salons et des rôles sur Discord… (moins d'une minute)</template>
      <template v-else-if="failed">
        La lecture sur Discord n'a pas abouti : réessayez dans un moment{{ typed ? ", ou saisissez l'ID" : "" }}.
      </template>
      <template v-else-if="directory?.read_at">
        Salons et rôles lus sur Discord le {{ formatDate(directory.read_at, "dayAndTime") }}.
      </template>
      <template v-else>
        Les salons et les rôles n'ont pas encore été lus sur Discord : {{ typed ? "saisissez l'ID, ou relisez-les" : "relisez-les" }}.
      </template>
    </output>
    <button type="button" class="btn btn-ghost btn-xs gap-1" :disabled="asking" @click="$emit('reread')">
      <i class="ph ph-arrows-clockwise" aria-hidden="true"></i> Relire
    </button>
  </div>
</template>
