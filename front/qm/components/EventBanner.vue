<script setup lang="ts">
/**
 * The running special events, one band each under the header, in the event's
 * colour, linking to its games; for a member, the gratitude campaigns open for
 * writing too (from `/users/me/`), linking to their page. The bands stay while
 * the event runs: they are the way back to it. The events reload on each page
 * change (from the cache when recent, at once after a write: an event switched
 * off loses its band without a page load).
 */
import { computed, onBeforeUnmount } from "vue";
import { RouterLink, useRouter } from "vue-router";

import { useSession } from "@shared/composables/useSession";
import { formatDate } from "@shared/format";

import { eventColors } from "../eventColors";
import { useSpecialEvents } from "../searchChoices";

const day = (iso: string) => formatDate(iso, "dayMonth");

const { events, active } = useSpecialEvents();
const stop = useRouter().afterEach((_to, _from, failure) => {
  if (!failure) void events.load();
});
onBeforeUnmount(stop);
const { session } = useSession();
/** Not while an admin views the site as a member: they would write in the member's name. */
const campaigns = computed(() => (session.user?.impersonator ? [] : (session.user?.gratitude_campaigns ?? [])));

const LINK =
  "font-bold text-inherit underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-current";
const BAND = "flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-4 py-1.5 text-sm";
</script>

<template>
  <section
    v-for="event in active"
    :key="event.id"
    :aria-label="`Événement en cours : ${event.name}`"
    :class="BAND"
    :style="eventColors(event.color)"
  >
    <span>
      <span v-if="event.emoji" aria-hidden="true">{{ event.emoji }} </span>
      <strong>{{ event.name }}</strong> : l'événement est en cours.
    </span>
    <RouterLink :to="`/annonces/?event=${event.id}`" :class="LINK">Voir ses annonces</RouterLink>
  </section>
  <section
    v-for="campaign in campaigns"
    :key="`letters-${campaign.id}`"
    :aria-label="`Campagne en cours : ${campaign.name}`"
    :class="BAND"
    :style="eventColors(campaign.color)"
  >
    <span>
      <span v-if="campaign.emoji" aria-hidden="true">{{ campaign.emoji }} </span>
      <strong>{{ campaign.name }}</strong> : écrivez vos lettres jusqu'au {{ day(campaign.closes_at) }}.
    </span>
    <RouterLink :to="`/lettres/${campaign.id}/`" :class="LINK">Écrire une lettre</RouterLink>
  </section>
</template>
