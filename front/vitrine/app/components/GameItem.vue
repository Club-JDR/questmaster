<script setup lang="ts">
/**
 * An open game on the home page, as a card: its cover image with the day in a
 * hexagon (gold for a campaign), its title linking to the announcement on
 * QuestMaster, system, time and GM, then format, seats and the seat gauge.
 */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ game: Site["PublicGame"]; href: string }>();

/** Above this, the figures alone: one mark per seat would not fit. */
const GAUGE_MAX_SEATS = 12;
</script>

<template>
  <li class="partie">
    <span class="partie-image">
      <GameImage :src="game.img" />
      <span class="hexa" :class="{ 'hexa-campagne': game.type === 'campaign' }" aria-hidden="true">
        <b>{{ numeroJour(game.date) }}</b><small>{{ moisCourt(game.date) }}</small>
      </span>
    </span>
    <span class="partie-corps">
      <a class="partie-titre" :href="href">{{ game.name }}</a>
      <small
        >{{ game.system }} ·
        <time :datetime="game.date"
          ><span aria-hidden="true">{{ jourCourt(game.date) }}</span
          ><span class="sr-only">{{ jourLong(game.date) }}</span></time
        >
        · avec {{ game.gm }}</small
      >
      <span class="partie-infos">
        <span class="badge badge-outline badge-primary badge-sm format">{{
          game.type === "campaign" ? "Campagne" : "One-shot"
        }}</span>
        <span class="places"
          >{{ placesLabel(game.party_size, game.player_count, false, game.party_selection) }}
          <span v-if="game.party_size <= GAUGE_MAX_SEATS" class="jauge" aria-hidden="true"
            ><i
              v-for="i in game.party_size"
              :key="i"
              :class="{ prise: i <= game.player_count }" /></span
        ></span>
      </span>
    </span>
  </li>
</template>
