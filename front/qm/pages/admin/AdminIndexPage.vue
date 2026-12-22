<script setup lang="ts">
/**
 * The admin dashboard (`/admin/`): « Ce qui m'attend », what waits for the
 * user in the sections they may open (`/admin/waiting/`), each count a link
 * to the list it counts. The sections themselves are in the sidebar. Its
 * guided tour has no first-visit banner: its button, `?visite=1` and the help
 * centre start it.
 */
import { computed } from "vue";

import PageTour from "@shared/components/PageTour.vue";

import { refreshWaiting, visibleWaiting, WAITING_ITEMS, waiting } from "../../admin/waiting";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { ADMIN_TOUR } from "../../tours";

const items = computed(() => visibleWaiting(WAITING_ITEMS, waiting.counts));
const nothingToDo = computed(() => items.value.every((item) => item.info || item.count === 0));
</script>

<template>
  <PageTour :steps="ADMIN_TOUR" />
  <AdminPageHeader title="QuestMaster Admin" icon="ph-gauge" />
  <section aria-labelledby="waiting-title" data-tour="admin-waiting">
    <h2 id="waiting-title" class="text-xl font-bold mb-3">Ce qui m'attend</h2>
    <div
      v-if="waiting.status !== 'ready' && waiting.status !== 'failed'"
      class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4"
      aria-busy="true"
    >
      <span class="sr-only">Chargement…</span>
      <div v-for="index in 3" :key="index" class="skeleton h-24"></div>
    </div>
    <div v-else-if="waiting.status === 'failed'" role="alert" class="alert">
      <span>Impossible de savoir ce qui vous attend pour l'instant.</span>
      <button type="button" class="btn btn-sm" @click="refreshWaiting()">Réessayer</button>
    </div>
    <p v-else-if="!items.length" class="text-base-content/70">
      Rien à suivre ici pour votre compte : vos sections sont dans le menu.
    </p>
    <template v-else>
      <p v-if="nothingToDo" class="text-base-content/70 mb-3">Rien ne vous attend pour l'instant.</p>
      <ul class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <li v-for="item in items" :key="item.key">
          <RouterLink
            :to="item.to"
            class="card bg-base-100 h-full hover:bg-base-200 focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            <div class="card-body p-4 flex-row items-center gap-4">
              <i class="ph text-3xl" :class="[item.icon, item.count ? 'text-primary' : '']" aria-hidden="true"></i>
              <div>
                <p class="text-3xl font-bold leading-none" :class="{ 'text-base-content/70': !item.count }">
                  {{ item.count }}
                </p>
                <p :class="item.count ? '' : 'text-base-content/70'">
                  {{ item.label }}
                </p>
              </div>
            </div>
          </RouterLink>
        </li>
      </ul>
    </template>
  </section>
</template>
