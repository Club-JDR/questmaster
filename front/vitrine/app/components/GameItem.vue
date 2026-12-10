<script setup lang="ts">
/**
 * One game on the home page: a hexagon with the day (gold for a campaign), its
 * title linking to the announcement on QuestMaster, system, date and GM, then
 * format and seats. `when` is the date to show: the game's for an open
 * announcement, the session's for an upcoming session.
 */
import type { Site } from "~/composables/usePublicApi";

type GameFields = Pick<
  Site["PublicGame"],
  "slug" | "name" | "type" | "system" | "gm" | "party_size" | "player_count"
>;

const props = defineProps<{ game: GameFields; when: string; href: string; closed?: boolean }>();

/** Above this, the figures alone: one mark per seat would not fit. */
const GAUGE_MAX_SEATS = 12;

const seats = computed(() => {
  if (props.closed) return "Inscriptions closes";
  const left = props.game.party_size - props.game.player_count;
  if (left <= 0) return "Complet";
  return `${left} place${left > 1 ? "s" : ""} sur ${props.game.party_size}`;
});
</script>

<template>
  <li class="partie">
    <span class="hexa" :class="{ 'hexa-campagne': game.type === 'campaign' }" aria-hidden="true">
      <b>{{ numeroJour(when) }}</b><small>{{ moisCourt(when) }}</small>
    </span>
    <span class="partie-corps">
      <a class="partie-titre" :href="href">{{ game.name }}</a>
      <small
        >{{ game.system }} ·
        <time :datetime="when"
          ><span aria-hidden="true">{{ jourCourt(when) }}</span
          ><span class="sr-only">{{ jourLong(when) }}</span></time
        >
        · avec {{ game.gm }}</small
      >
      <span class="partie-infos">
        <span class="badge badge-outline badge-primary badge-sm format">{{
          game.type === "campaign" ? "Campagne" : "One-shot"
        }}</span>
        <span>{{ seats }}</span>
        <span v-if="!closed && game.party_size <= GAUGE_MAX_SEATS" class="jauge" aria-hidden="true"
          ><i v-for="i in game.party_size" :key="i" :class="{ prise: i <= game.player_count }"
        /></span>
      </span>
    </span>
  </li>
</template>
