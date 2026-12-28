<script setup lang="ts">
/**
 * Every guided tour the reader may take (`/aide/visites/`, the « Aide » menu): by whom
 * it is for, each started on its page (`?visite=1`), the ones started on this device
 * marked « Faite ». A visitor sees the public ones, and is told the rest needs logging in.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import { useSession } from "@shared/composables/useSession";
import { tourKey, toursDone } from "@shared/tourDone";

import { mayOpenTour, startLink, TOUR_GROUPS } from "../tourPages";

const { session } = useSession();
const user = computed(() => session.user as Schemas["User"] | null);
// Read once: the list is left to start a tour, and read again on coming back.
const done = toursDone();
const isDone = (path: string) => {
  const [page, query] = path.split("?");
  return done.has(tourKey(page!, new URLSearchParams(query).get("onglet")));
};

const action = (path: string) => (isDone(path) ? "Refaire la visite" : "Faire la visite");

const groups = computed(() =>
  TOUR_GROUPS.map((group) => ({
    ...group,
    tours: group.tours.filter((tour) => mayOpenTour(tour, Boolean(group.admin), user.value)),
  })).filter((group) => group.tours.length),
);
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-compass" aria-hidden="true"></i> Visites guidées
  </h1>

  <div class="space-y-6 max-w-3xl mx-auto">
    <p>
      Une visite fait le tour d'une page, étape par étape, sur la page elle-même. Elle ne change rien et s'arrête quand
      vous voulez. Chaque page qui en a une la propose aussi avec son bouton <strong>Visite guidée</strong>, en haut à droite.
    </p>
    <p v-if="!user" class="alert text-sm" role="note">
      <i class="ph ph-info" aria-hidden="true"></i>
      <span>Connectez-vous pour les visites de votre profil, et celles des MJ et des admins.</span>
    </p>

    <section v-for="(group, index) in groups" :key="group.title" :aria-labelledby="`tours-${index}`" class="space-y-2">
      <h2 :id="`tours-${index}`" class="font-bold text-xl">{{ group.title }}</h2>
      <ul class="grid gap-2 sm:grid-cols-2">
        <li v-for="tour in group.tours" :key="tour.path" class="card bg-base-100">
          <div class="card-body p-4 gap-1">
            <p class="font-semibold flex flex-wrap items-center gap-2">
              {{ tour.label }}
              <span v-if="isDone(tour.path)" class="badge badge-sm badge-outline gap-1">
                <i class="ph ph-check" aria-hidden="true"></i> Faite
              </span>
            </p>
            <p class="text-sm text-base-content/70">{{ tour.summary }}</p>
            <RouterLink
              :to="startLink(tour)"
              class="link link-primary text-sm self-start py-1"
              :aria-label="`${action(tour.path)} : ${tour.label}`"
              >{{ action(tour.path) }}</RouterLink
            >
          </div>
        </li>
      </ul>
    </section>

    <p class="text-sm text-base-content/70">
      La page d'une partie et sa gestion par son MJ ont aussi leur visite : son bouton est en haut de la page de la partie.
    </p>
  </div>
</template>
