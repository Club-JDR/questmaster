<script setup lang="ts">
/** A profile's current games (open and closed), as a player or as the GM. */
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";

import { EVERY_STATUS } from "../../games";
import GameCardGrid from "../games/GameCardGrid.vue";

const props = defineProps<{ games: Schemas["MemberProfile"]["games"]; name: string; own: boolean }>();

type Role = "player" | "gm";
const role = ref<Role>(props.games.player.length || !props.games.gm.length ? "player" : "gm");

const roles = computed(() => [
  { key: "player" as Role, label: `En joueur·euse (${props.games.player.length})` },
  { key: "gm" as Role, label: `En MJ (${props.games.gm.length})` },
]);
const shown = computed(() => props.games[role.value]);
const allLink = computed(() => {
  if (props.own) {
    const query = new URLSearchParams({ mine: role.value, ...EVERY_STATUS });
    return { to: `/annonces/?${query}`, label: role.value === "gm" ? "Toutes mes annonces en MJ" : "Toutes mes parties" };
  }
  if (role.value !== "gm") return null;
  const query = new URLSearchParams({ gm: props.name, ...EVERY_STATUS });
  return { to: `/annonces/?${query}`, label: `Toutes les annonces de ${props.name}` };
}
);
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-games">
    <div class="card-body p-4 sm:p-6">
      <h2 id="profile-games" class="card-title text-xl font-black">Parties en cours</h2>
      <ViewSwitch v-model="role" class="mt-2 mb-2" label="Rôle" :items="roles" />
      <EmptyState v-if="!shown.length" icon="ph-dice-five" text="Aucune partie en cours." />
      <GameCardGrid v-else :games="shown" />
      <p v-if="allLink" class="text-right mt-2">
        <RouterLink :to="allLink.to" class="link link-primary text-sm">
          {{ allLink.label }} <i class="ph ph-arrow-right" aria-hidden="true"></i>
        </RouterLink>
      </p>
    </div>
  </section>
</template>
