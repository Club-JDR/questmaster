<script setup lang="ts">
/**
 * An article's announcement on Discord: whether, and in which channel (any text channel of
 * the server but the games' own, by category). Once it is announced, only its date: an
 * article is announced once.
 */
import { computed } from "vue";

import { apiGet } from "@shared/api/client";
import { useResource } from "@shared/composables/useResource";
import { formatSessionDay, formatTime, fromNaiveUtc } from "@shared/format";
import { LABEL } from "@shared/forms";

import { byCategory } from "../../admin/discordDirectory";

defineProps<{ announcedAt: string | null }>();
const announce = defineModel<boolean>("announce", { required: true });
/** The channel's id, blank for the default one. */
const channelId = defineModel<string>("channelId", { required: true });

const channels = useResource(() => apiGet("/site/announce-channels/"));
const choices = computed(() => channels.data.value?.channels ?? []);
const groups = computed(() => byCategory(choices.value));
const hasDefault = computed(() => channels.data.value?.has_default ?? true);
/** The saved channel is no longer one of the list: it stays until another is chosen. */
const unlisted = computed(
  () => channelId.value !== "" && !choices.value.some((channel) => channel.channel_id === channelId.value),
);
</script>

<template>
  <p v-if="announcedAt" class="text-sm flex gap-2 items-center">
    <i class="ph ph-discord-logo" aria-hidden="true"></i>
    Annoncé sur Discord le {{ formatSessionDay(fromNaiveUtc(announcedAt)) }} à {{ formatTime(fromNaiveUtc(announcedAt)) }}
  </p>
  <fieldset v-else class="space-y-2">
    <legend class="sr-only">Annonce sur Discord</legend>
    <label class="flex items-center gap-2 cursor-pointer">
      <input id="announce" v-model="announce" type="checkbox" class="checkbox checkbox-sm" aria-describedby="announce-help" />
      <span class="text-sm">Annoncer sur Discord</span>
    </label>
    <p id="announce-help" class="text-sm text-base-content/70 mt-1">
      Une seule fois, dans la minute où l'article est en ligne : le titre, le chapeau, la couverture et le lien.
    </p>
    <div v-if="announce" class="flex flex-col gap-1">
      <label for="announce_channel_id" :class="LABEL">Salon de l'annonce</label>
      <select id="announce_channel_id" v-model="channelId" class="select select-bordered w-full" :required="!hasDefault">
        <option value="">{{ hasDefault ? "Salon par défaut" : "Choisir un salon" }}</option>
        <option v-if="unlisted" :value="channelId">Salon déjà choisi</option>
        <template v-for="[category, items] in groups" :key="category">
          <optgroup v-if="category" :label="category">
            <option v-for="channel in items" :key="channel.channel_id" :value="channel.channel_id">#{{ channel.label }}</option>
          </optgroup>
          <template v-else>
            <option v-for="channel in items" :key="channel.channel_id" :value="channel.channel_id">#{{ channel.label }}</option>
          </template>
        </template>
      </select>
      <p v-if="channels.state.value === 'failed'" role="alert" class="text-sm text-error-accent">
        Impossible de charger les autres salons.
      </p>
      <p v-else-if="channels.data.value && !hasDefault" class="text-xs text-base-content/70">
        Aucun salon par défaut : il se règle dans les paramètres (<code>NEWS_CHANNEL_ID</code>).
      </p>
    </div>
  </fieldset>
</template>
