<script setup lang="ts">
/**
 * A profile's play wishes: the systems as a player and as the GM (with their
 * note), the ambiences, the VTTs; the availability on one's own profile only,
 * where a button turns the section into its form.
 */
import { computed, defineAsyncComponent, nextTick, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";

import { AMBIENCES } from "../../gameDetails";

// The form stays out of the profile's chunk: loaded when one edits.
const PlayerPreferencesEditor = defineAsyncComponent(() => import("./PlayerPreferencesEditor.vue"));

const props = defineProps<{ interests: Schemas["MemberProfile"]["interests"]; own: boolean }>();
const editing = defineModel<boolean>("editing", { default: false });
const emit = defineEmits<{ saved: [message: string] }>();

// The button and the form take each other's place: the focus follows.
const title = ref<HTMLElement | null>(null);
const editButton = ref<HTMLElement | null>(null);
watch(editing, async (value) => {
  await nextTick();
  (value ? title.value : editButton.value)?.focus();
});

const DAYS = ["", "Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];

const roles = computed(() => [
  {
    key: "player",
    title: "En joueur·euse",
    icon: "ph-user",
    tone: "text-oneshot-accent",
    systems: props.interests.systems.player,
  },
  {
    key: "gm",
    title: "En MJ",
    icon: "ph-crown",
    tone: "text-campaign-accent",
    systems: props.interests.systems.gm,
  },
]);
const plural = (n: number) => `${n} système${n > 1 ? "s" : ""}`;
const time = (value: string) => value.replace(":", "h");
const nothing = computed(
  () =>
    !props.interests.systems.player.length &&
    !props.interests.systems.gm.length &&
    !props.interests.ambiences.length &&
    !props.interests.vtts.length,
);
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-interests">
    <div class="card-body p-4 sm:p-6">
      <div class="flex flex-wrap items-center gap-3">
        <h2 id="profile-interests" ref="title" tabindex="-1" class="card-title text-xl font-black">Envies de jeu</h2>
        <button data-tour="profile-wishes-edit" v-if="own && !editing" ref="editButton" type="button" class="btn btn-sm ml-auto" @click="editing = true">
          <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier mes envies de jeu
        </button>
      </div>
      <PlayerPreferencesEditor
        v-if="own && editing"
        @saved="emit('saved', $event)"
        @cancel="editing = false"
      />
      <EmptyState v-else-if="nothing && !own" section text="Pas encore d'envies de jeu déclarées." />
      <template v-else>
        <h3 class="font-bold mt-2">Systèmes</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div v-for="role in roles" :key="role.key" class="rounded-box bg-base-200 p-4">
            <p class="flex items-center gap-2 font-bold text-sm mb-2" :class="role.tone">
              <i class="ph" :class="role.icon" aria-hidden="true"></i> {{ role.title }}
              <span class="ml-auto font-normal text-xs text-base-content/70">{{ plural(role.systems.length) }}</span>
            </p>
            <ul v-if="role.systems.length" class="space-y-1.5">
              <li v-for="system in role.systems" :key="system.id" class="rounded-box bg-base-100 px-3 py-2">
                <RouterLink :to="`/systemes/${system.id}/`" class="link link-hover font-bold">{{
                  system.name
                }}</RouterLink>
                <p v-if="system.note" class="text-xs text-base-content/70">« {{ system.note }} »</p>
              </li>
            </ul>
            <EmptyState v-else section text="Aucun pour l'instant." />
          </div>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-4">
          <div class="rounded-box bg-base-200 p-4">
            <h3 class="font-bold text-sm mb-2">Ambiances</h3>
            <ul v-if="interests.ambiences.length" class="flex flex-wrap gap-1.5">
              <li v-for="ambience in interests.ambiences" :key="ambience" class="badge bg-base-100 gap-1">
                <i class="ph" :class="AMBIENCES[ambience]?.icon" aria-hidden="true"></i>
                {{ AMBIENCES[ambience]?.label ?? ambience }}
              </li>
            </ul>
            <p v-else class="text-sm text-base-content/70">Toutes.</p>
          </div>
          <div class="rounded-box bg-base-200 p-4">
            <h3 class="font-bold text-sm mb-2">VTT</h3>
            <ul v-if="interests.vtts.length" class="flex flex-wrap gap-1.5">
              <li v-for="vtt in interests.vtts" :key="vtt.id" class="badge bg-base-100">{{ vtt.name }}</li>
            </ul>
            <p v-else class="text-sm text-base-content/70">Tous.</p>
          </div>
          <div v-if="own && interests.availability" class="rounded-box bg-base-200 p-4">
            <h3 class="font-bold text-sm flex items-center gap-1.5">
              <i class="ph ph-lock-simple" aria-hidden="true"></i> Disponibilités
            </h3>
            <p class="text-xs text-base-content/70 mb-2">Visibles par vous seul·e.</p>
            <ul v-if="interests.availability.length" class="text-sm space-y-0.5">
              <li v-for="(window, index) in interests.availability" :key="index">
                {{ DAYS[window.weekday] }} · {{ time(window.start) }} – {{ time(window.end) }}
              </li>
            </ul>
            <EmptyState v-else section text="Aucune indiquée." />
          </div>
        </div>
      </template>
    </div>
  </section>
</template>
