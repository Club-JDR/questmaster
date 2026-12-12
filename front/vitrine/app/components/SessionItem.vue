<script setup lang="ts">
/**
 * A game's next session on the home page, one line of the agenda: a thumbnail
 * of the announcement, the date over the title (like the news), system and GM,
 * then format and seats on the right.
 */
import type { Site } from "~/composables/usePublicApi";

defineProps<{ session: Site["PublicSession"]; href: string }>();
</script>

<template>
  <li class="session">
    <GameImage :src="session.img" />
    <span class="session-corps">
      <small class="session-date"
        ><time :datetime="session.start"
          ><span aria-hidden="true">{{ dateCourte(session.start) }}</span
          ><span class="sr-only">{{ jourLong(session.start) }}</span></time
        ></small
      >
      <a class="session-titre" :href="href">{{ session.name }}</a>
      <small class="session-meta">{{ session.system }} · avec {{ session.gm }}</small>
    </span>
    <span class="session-infos">
      <span class="badge badge-outline badge-primary badge-sm format">{{
        session.type === "campaign" ? "Campagne" : "One-shot"
      }}</span>
      <span>{{
        placesLabel(
          session.party_size,
          session.player_count,
          session.status === "closed",
          session.party_selection,
        )
      }}</span>
    </span>
  </li>
</template>
