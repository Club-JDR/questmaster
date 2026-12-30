<script setup lang="ts">
/**
 * Badge leaderboard (`/badges/classement/`): global top 10s per badge, or the
 * events' boards (`?scope=events`), a special event's top players/GMs once one
 * is picked (`?event=<id>`).
 * Public: the endpoints serve anonymous callers.
 */
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import SkeletonTable from "@shared/components/SkeletonTable.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";
import { isLoadError, useResource } from "@shared/composables/useResource";

import LeaderboardTable from "../components/LeaderboardTable.vue";
import StaleToast from "../components/StaleToast.vue";
import { LABEL } from "@shared/forms";

type Mode = "global" | "events";

const route = useRoute();
const router = useRouter();

function parseEventId(value: unknown): number | null {
  const id = Number(typeof value === "string" ? value : Number.NaN);
  return Number.isInteger(id) && id > 0 ? id : null;
}

const selectedEventId = computed(() => parseEventId(route.query.event));
const mode = computed<Mode>(() =>
  selectedEventId.value !== null || route.query.scope === "events" ? "events" : "global",
);
/** The events' query: the event shown, else only the scope. */
const eventsQuery = (event: string) => (event ? { event } : { scope: "events" });
const modeLinks = computed(() => [
  { key: "global" as const, label: "Global", to: { query: {} } },
  {
    key: "events" as const,
    label: "Événements",
    to: { query: eventsQuery(selectedEventId.value ? String(selectedEventId.value) : "") },
  },
]);
const pickedEvent = ref("");
// The select follows the URL, back button included.
watch(selectedEventId, (id) => (pickedEvent.value = id ? String(id) : ""), { immediate: true });

const global = useResource(
  async () => {
    const [boards, events] = await Promise.all([apiGet("/leaderboards/"), apiGet("/special-events/")]);
    return { boards, events };
  },
  { key: () => "leaderboards" },
);
const badges = computed(() => global.data.value?.boards ?? null);
const badgesState = global.state;
const events = computed(() => global.data.value?.events ?? []);

const board = useResource(
  () => apiGet("/special-events/{id}/leaderboard/", { id: selectedEventId.value as number }),
  { immediate: false, key: () => `leaderboard ${selectedEventId.value}` },
);
const eventState = computed(() => (selectedEventId.value === null ? "idle" : board.state.value));
const eventBoard = computed(() => (eventState.value === "ready" ? board.data.value : null));
watch(selectedEventId, (id) => id !== null && void board.load(), { immediate: true });

function showEvent(): void {
  void router.replace({ query: eventsQuery(pickedEvent.value) });
}

const eventLabel = (event: Schemas["SpecialEvent"]) =>
  [event.emoji, event.name, event.active ? "" : "(terminé)"].filter(Boolean).join(" ");
const swatch = (color: number | null) =>
  color === null ? undefined : `#${color.toString(16).padStart(6, "0")}`;
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-trophy" aria-hidden="true"></i> Classement des badges
  </h1>

  <div class="flex justify-center mb-4">
    <ViewSwitch :model-value="mode" label="Portée du classement" :items="modeLinks" />
  </div>

  <LoadStatus
    v-if="isLoadError(badgesState)"
    state="failed"
    failed="Impossible de charger le classement."
    :retry="global.load"
  />
  <LoadStatus
    v-else-if="badgesState !== 'ready'"
    state="loading"
    loading="Chargement du classement…"
    skeleton="boards"
  />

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
        <span id="event-select-label" :class="LABEL">Évènement</span>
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
    <LoadStatus v-else-if="eventState === 'loading'" state="loading" loading="Chargement de l'événement…">
      <!-- The event's name, then its two tables. -->
      <template #skeleton>
        <p class="text-center text-lg mb-4"><span class="skeleton inline-block align-middle h-5 w-56"></span></p>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div v-for="board in 2" :key="board" class="card bg-base-100">
            <div class="card-body">
              <div class="card-title justify-center w-full">
                <span class="skeleton inline-block align-middle h-5 w-40"></span>
              </div>
              <SkeletonTable bare small :rows="10" :columns="3" :actions="false" />
            </div>
          </div>
        </div>
      </template>
    </LoadStatus>
    <LoadStatus
      v-else-if="eventState !== 'idle' && isLoadError(eventState)"
      :state="eventState === 'not-found' ? 'not-found' : 'failed'"
      not-found="Événement introuvable."
      failed="Impossible de charger cet événement."
      :retry="board.load"
    />
    <EmptyState v-else-if="events.length === 0" icon="ph-trophy" text="Aucun évènement spécial n'a encore été créé." />
    <div v-else role="alert" class="alert alert-info text-sm">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Sélectionnez un évènement pour afficher son classement.</span>
    </div>
  </section>
  <StaleToast :stale="global.stale.value || board.stale.value" />
</template>
