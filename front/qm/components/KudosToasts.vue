<script setup lang="ts">
/**
 * The kudos a member has not seen yet, as toasts under the header, on the right
 * (loaded only when `/users/me/` counts some): three at most, newest on top,
 * then "+N autres". Each stays until dismissed (no timeout, WCAG 2.2.1); the
 * focus is never moved. Not shown while an admin views the site as the member.
 */
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import { logUnexpected } from "@shared/errors";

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

function title(kudos: Schemas["Kudos"]): string {
  return kudos.message ? `Message de ${kudos.giver.name}` : `${kudos.giver.name} vous a laissé un pouce`;
}

/** Dismissed at once on screen; recorded in the background (best effort). */
function dismiss(kudos: Schemas["Kudos"]): void {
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
            <div class="avatar shrink-0">
              <div class="w-9 rounded-full"><img :src="kudos.giver.avatar" alt="" /></div>
            </div>
            <div class="flex-1 min-w-0">
              <p class="text-sm font-bold">
                <i class="ph ph-thumbs-up text-primary" aria-hidden="true"></i> {{ title(kudos) }}
              </p>
              <p v-if="kudos.game" class="text-xs text-base-content/70 truncate">pour {{ kudos.game.name }}</p>
            </div>
            <button
              type="button"
              class="btn btn-ghost btn-sm btn-square"
              :aria-label="`Fermer le message de ${kudos.giver.name}`"
              @click="dismiss(kudos)"
            >
              <i class="ph ph-x" aria-hidden="true"></i>
            </button>
          </div>
          <p v-if="kudos.message" class="text-sm line-clamp-2 break-words">« {{ kudos.message }} »</p>
        </div>
      </li>
    </ul>
    <div class="flex flex-wrap justify-end gap-2">
      <RouterLink v-if="extra > 0" to="/profil/?onglet=remerciements" class="btn btn-sm shadow">
        +{{ extra }} autre{{ extra > 1 ? "s" : "" }} : voir les remerciements
      </RouterLink>
      <button v-if="total > 1" type="button" class="btn btn-sm shadow" @click="dismissAll">Tout fermer</button>
    </div>
  </section>
</template>
