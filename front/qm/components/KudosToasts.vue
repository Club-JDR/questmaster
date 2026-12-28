<script setup lang="ts">
/**
 * The kudos and gratitude letters a member has not seen yet (a letter once its
 * campaign is delivered; its writer unnamed when anonymous), as toasts under the header, on the right
 * (loaded only when `/users/me/` counts some): three at most, newest on top,
 * then "+N autres". Each stays until dismissed (no timeout, WCAG 2.2.1); the
 * focus is never moved. Not shown while an admin views the site as the member.
 */
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import CloseButton from "@shared/components/CloseButton.vue";
import { logUnexpected } from "@shared/errors";
import UserAvatar from "@shared/components/UserAvatar.vue";

/** A sender who did not sign: the silhouette, never a photo. */
const ANONYMOUS = { name: "Anonyme", avatar: null };

const MAX_SHOWN = 3;

const waiting = ref<Schemas["Kudos"][]>([]);
const total = ref(0);

onMounted(async () => {
  try {
    const unseen = await apiGet("/users/me/kudos/unseen/");
    waiting.value = unseen.items;
    total.value = unseen.total;
  } catch (error) {
    logUnexpected("Unseen kudos not loaded", error);
  }
});

const shown = computed(() => waiting.value.slice(0, MAX_SHOWN));
const extra = computed(() => total.value - shown.value.length);

type Kudos = Schemas["Kudos"];

/** Who wrote it, or "Quelqu'un" for an anonymous letter. */
const writer = (kudos: Kudos) => kudos.giver?.name ?? "Quelqu'un";

function title(kudos: Kudos): string {
  if (kudos.campaign) {
    return kudos.giver ? `Lettre de ${kudos.giver.name}` : "Une lettre anonyme";
  }
  return kudos.message ? `Message de ${writer(kudos)}` : `${writer(kudos)} vous a laissé un pouce`;
}

/** Where "voir" leads: the letters or the kudos of one's profile. */
const listLink = (letters: boolean) => `/profil/?onglet=remerciements${letters ? "#lettres" : ""}`;
const anyLetter = computed(() => waiting.value.some((kudos) => kudos.campaign));

/** Dismissed at once on screen; recorded in the background (best effort). */
function dismiss(kudos: Kudos): void {
  waiting.value = waiting.value.filter((k) => k.id !== kudos.id);
  total.value -= 1;
  apiSend("post", "/kudos/{kudosId}/seen/", { kudosId: kudos.id }).catch((error: unknown) =>
    logUnexpected("Kudos not marked seen", error),
  );
}

function dismissAll(): void {
  waiting.value = [];
  total.value = 0;
  apiSend("post", "/users/me/kudos/seen/", {}).catch((error: unknown) =>
    logUnexpected("Kudos not marked seen", error),
  );
}
</script>

<template>
  <section
    v-if="shown.length"
    aria-label="Remerciements reçus"
    class="fixed right-4 top-20 z-40 w-[min(22rem,calc(100vw-2rem))] flex flex-col gap-2"
  >
    <!-- No TransitionGroup: it would land in the shared Vue chunk, at first load. -->
    <ul class="flex flex-col gap-2" aria-live="polite">
      <li v-for="kudos in shown" :key="kudos.id" class="card bg-base-100 shadow-lg border border-base-300">
        <div class="card-body p-3 gap-1.5">
          <div class="flex items-start gap-2.5">
            <UserAvatar :user="kudos.giver ?? ANONYMOUS" />
            <div class="flex-1 min-w-0">
              <p class="text-sm font-bold">
                <i
                  class="ph text-primary"
                  :class="kudos.campaign ? 'ph-envelope-simple' : 'ph-thumbs-up'"
                  aria-hidden="true"
                ></i>
                {{ title(kudos) }}
              </p>
              <p v-if="kudos.campaign" class="text-xs text-base-content/70 truncate">
                {{ kudos.campaign.name }}
              </p>
              <p v-else-if="kudos.game" class="text-xs text-base-content/70 truncate">pour {{ kudos.game.name }}</p>
            </div>
            <CloseButton :label="`Fermer le message de ${writer(kudos)}`" @click="dismiss(kudos)" />
          </div>
          <!-- A preview: a GIF shown small. -->
          <!-- eslint-disable vue/no-v-html -- sanitized by the API -->
          <div
            v-if="kudos.message_html"
            class="prose prose-sm max-w-none line-clamp-3 break-words [&_img]:max-h-24 [&_img]:my-1"
            v-html="kudos.message_html"
          ></div>
          <!-- eslint-enable vue/no-v-html -->
          <RouterLink v-if="kudos.campaign" :to="listLink(true)" class="link text-sm">Lire la lettre</RouterLink>
        </div>
      </li>
    </ul>
    <div class="flex flex-wrap justify-end gap-2">
      <RouterLink v-if="extra > 0" :to="listLink(anyLetter)" class="btn btn-sm shadow">
        +{{ extra }} autre{{ extra > 1 ? "s" : "" }} : voir les remerciements
      </RouterLink>
      <button v-if="total > 1" type="button" class="btn btn-sm shadow" @click="dismissAll">Tout fermer</button>
    </div>
  </section>
</template>
