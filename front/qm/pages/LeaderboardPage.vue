<script setup lang="ts">
/**
 * Badge leaderboard (`/badges/classement/`): global top 10s per badge, or a
 * special event's top players/GMs (`?event=<id>`). First page of the Vue front.
 * Public, like the Jinja page it replaces: the endpoints serve anonymous callers.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { ApiError, apiGet, type Schemas } from "@shared/api/client";

import LeaderboardTable from "../components/LeaderboardTable.vue";

type Mode = "global" | "events";
type LoadState = "idle" | "loading" | "ready" | "failed";

const route = useRoute();
const router = useRouter();

function parseEventId(value: unknown): number | null {
  const id = Number(typeof value === "string" ? value : NaN);
  return Number.isInteger(id) && id > 0 ? id : null;
}

const selectedEventId = computed(() => parseEventId(route.query.event));
const mode = ref<Mode>(selectedEventId.value ? "events" : "global");
const pickedEvent = ref(selectedEventId.value ? String(selectedEventId.value) : "");

const badges = ref<Schemas["BadgeLeaderboards"] | null>(null);
const badgesState = ref<LoadState>("idle");
const events = ref<Schemas["SpecialEvent"][]>([]);
const eventBoard = ref<Schemas["EventLeaderboard"] | null>(null);
const eventState = ref<LoadState | "not-found">("idle");

async function loadGlobal(): Promise<void> {
  badgesState.value = "loading";
  try {
    const [boards, eventList] = await Promise.all([
      apiGet("/leaderboards/"),
      apiGet("/special-events/"),
    ]);
    badges.value = boards;
    events.value = eventList;
    badgesState.value = "ready";
  } catch {
    badgesState.value = "failed";
  }
}

async function loadEvent(id: number | null): Promise<void> {
  eventBoard.value = null;
  if (id === null) {
    eventState.value = "idle";
    return;
  }
  eventState.value = "loading";
  try {
    eventBoard.value = await apiGet("/special-events/{id}/leaderboard/", { id });
    eventState.value = "ready";
  } catch (error) {
    eventState.value = error instanceof ApiError && error.status === 404 ? "not-found" : "failed";
  }
}

void loadGlobal();
watch(selectedEventId, (id) => void loadEvent(id), { immediate: true });

function showEvent(): void {
  const query = pickedEvent.value ? { event: pickedEvent.value } : {};
  void router.replace({ query });
}

const eventLabel = (event: Schemas["SpecialEvent"]) =>
  `${event.emoji ? `${event.emoji} ` : ""}${event.name}${event.active ? "" : " (terminé)"}`;
const swatch = (color: number | null) =>
  color === null ? undefined : `#${color.toString(16).padStart(6, "0")}`;
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-trophy" aria-hidden="true"></i> Classement des badges
  </h1>

  <div class="flex justify-center mb-4">
    <div class="join" role="group" aria-label="Portée du classement">
      <button
        type="button"
        class="join-item btn btn-sm"
        :class="{ 'btn-primary btn-active': mode === 'global' }"
        :aria-pressed="mode === 'global'"
        @click="mode = 'global'"
      >
        Global
      </button>
      <button
        type="button"
        class="join-item btn btn-sm"
        :class="{ 'btn-primary btn-active': mode === 'events' }"
        :aria-pressed="mode === 'events'"
        @click="mode = 'events'"
      >
        Événements
      </button>
    </div>
  </div>

  <div v-if="badgesState === 'failed'" role="alert" class="alert alert-error">
    <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
    <span>Impossible de charger le classement. Réessayez dans un instant.</span>
  </div>
  <p v-else-if="badgesState !== 'ready'" role="status" class="text-center">
    Chargement du classement…
  </p>

  <section v-else-if="mode === 'global' && badges" aria-label="Classement global">
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
      <div class="space-y-6">
        <LeaderboardTable
          title="Top 10 joueurs — OS"
          :entries="badges.oneshot_players"
          accent-class="text-oneshot-accent"
        />
        <LeaderboardTable
          title="Top 10 joueurs — Campagnes"
          :entries="badges.campaign_players"
          accent-class="text-campaign-accent"
        />
      </div>
      <div class="space-y-6">
        <LeaderboardTable
          title="Top 10 MJs — OS"
          :entries="badges.oneshot_gms"
          accent-class="text-oneshot-accent"
        />
        <LeaderboardTable
          title="Top 10 MJs — Campagnes"
          :entries="badges.campaign_gms"
          accent-class="text-campaign-accent"
        />
      </div>
    </div>
  </section>

  <section v-else-if="mode === 'events'" aria-label="Classement par événement">
    <form class="flex flex-wrap items-end justify-center gap-3 mb-6" @submit.prevent="showEvent">
      <label class="form-control">
        <span class="label-text" id="event-select-label">Évènement</span>
        <select
          v-model="pickedEvent"
          class="select select-bordered"
          name="event"
          aria-labelledby="event-select-label"
        >
          <option value="">— Choisir un évènement —</option>
          <option v-for="event in events" :key="event.id" :value="String(event.id)">
            {{ eventLabel(event) }}
          </option>
        </select>
      </label>
      <button type="submit" class="btn btn-primary">
        <i class="ph ph-magnifying-glass" aria-hidden="true"></i> Afficher
      </button>
    </form>

    <template v-if="eventState === 'ready' && eventBoard">
      <h2 class="text-center font-bold text-lg mb-4">
        <span
          v-if="swatch(eventBoard.event.color)"
          class="inline-block size-3 rounded-full align-middle mr-1"
          :style="{ backgroundColor: swatch(eventBoard.event.color) }"
          aria-hidden="true"
        ></span>
        {{ eventBoard.event.emoji ? `${eventBoard.event.emoji} ` : "" }}{{ eventBoard.event.name }}
      </h2>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <LeaderboardTable
          title="Top 10 joueurs"
          :entries="eventBoard.players"
          accent-class="text-oneshot-accent"
          unit-label="Annonces"
        />
        <LeaderboardTable
          title="Top 10 MJs"
          :entries="eventBoard.gms"
          accent-class="text-campaign-accent"
          unit-label="Annonces"
        />
      </div>
    </template>
    <p v-else-if="eventState === 'loading'" role="status" class="text-center">
      Chargement de l'événement…
    </p>
    <div v-else-if="eventState === 'not-found'" role="alert" class="alert alert-warning">
      <i class="ph ph-warning text-lg" aria-hidden="true"></i>
      <span>Événement introuvable.</span>
    </div>
    <div v-else-if="eventState === 'failed'" role="alert" class="alert alert-error">
      <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
      <span>Impossible de charger cet événement. Réessayez dans un instant.</span>
    </div>
    <div v-else-if="events.length === 0" role="alert" class="alert alert-info">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Aucun évènement spécial n'a encore été créé.</span>
    </div>
    <div v-else role="alert" class="alert alert-info">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Sélectionnez un évènement pour afficher son classement.</span>
    </div>
  </section>
</template>
