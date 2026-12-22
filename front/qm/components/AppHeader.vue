<script setup lang="ts">
/**
 * QuestMaster's header: the club header with the "Annonces" link and the
 * app's menus, the quick search, "+ Annonce" (GMs who may post), the theme
 * toggle and the user menu.
 */
import { computed, ref, watch } from "vue";
import { RouterLink, useRoute } from "vue-router";

import type { Schemas } from "@shared/api/client";
import ClubHeader from "@shared/components/ClubHeader.vue";
import { loginUrl, logout, useSession } from "@shared/composables/useSession";

import { headerGroups } from "../admin/sections";
import { badgeCount, clearWaiting, refreshWaiting, waiting } from "../admin/waiting";
import { closeDrafts } from "../gameDraft";
import { buildMenus, mayPost, showsAdmin } from "../navigation";
import { mayLeave } from "../unsaved";
import AdminBadge from "./admin/AdminBadge.vue";
import NavEntries from "./NavEntries.vue";
import PowerBar from "./PowerBar.vue";
import ThemeToggle from "./ThemeToggle.vue";

const route = useRoute();
const { session } = useSession();
const user = computed(() => session.user as Schemas["User"] | null);

const menus = buildMenus();
// The daily admin sections the user may open; the rest is one click away on /admin/.
const adminGroups = computed(() => headerGroups(user.value));
// What waits in them: on « Admin » itself, so it shows with the menu closed.
const adminBadge = computed(() =>
  badgeCount(
    adminGroups.value.flatMap((group) => group.sections.flatMap((section) => section.waiting ?? [])),
    waiting.counts,
  ),
);
watch(
  () => (showsAdmin(user.value) ? user.value?.id : null),
  (id) => {
    clearWaiting();
    if (id) void refreshWaiting();
  },
  { immediate: true },
);
function onAdminToggle(event: Event): void {
  if ((event.target as HTMLDetailsElement).open) void refreshWaiting();
}
const userMenuOpen = ref(false);

async function leave(): Promise<void> {
  if (!(await mayLeave())) return;
  closeDrafts();
  await logout();
}
</script>

<template>
  <ClubHeader home-url="/" dense brand-id="brand">
    <template #wordmark
      >Q<span class="wordmark-petit">uest</span>M<span class="wordmark-petit">aster</span></template
    >
    <template #nav>
      <li>
        <RouterLink
          id="annoncesLink"
          to="/annonces/"
          data-tour="nav-annonces"
          >Annonces</RouterLink
        >
      </li>
      <li v-for="menu in menus" :key="menu.id">
        <details>
          <summary :id="menu.id" :data-tour="`nav-${menu.id}`">{{ menu.label }}</summary>
          <ul class="bg-base-100 text-base-content z-50 w-56 p-2">
            <NavEntries :entries="menu.entries" :user="user" with-ids />
          </ul>
        </details>
      </li>
      <li v-if="showsAdmin(user)">
        <details @toggle="onAdminToggle">
          <summary id="adminMenu" data-tour="nav-adminMenu" class="font-bold text-error">Admin <AdminBadge :count="adminBadge" /></summary>
          <ul class="bg-base-100 text-base-content z-50 w-64 p-2">
            <template v-for="group in adminGroups" :key="group.label">
              <li class="menu-title">{{ group.label }}</li>
              <li v-for="section in group.sections" :key="section.href">
                <RouterLink :to="section.href"
                  >{{ section.label }} <AdminBadge :count="badgeCount(section.waiting, waiting.counts)"
                /></RouterLink>
              </li>
            </template>
            <li :class="{ 'border-t border-base-300 mt-1 pt-1': adminGroups.length }">
              <RouterLink id="adminAllLink" to="/admin/"
                >Toute l'administration <i class="ph ph-arrow-right" aria-hidden="true"></i
              ></RouterLink>
            </li>
          </ul>
        </details>
      </li>
    </template>
    <template #actions>
      <PowerBar />
      <RouterLink
        v-if="mayPost(user)"
        id="postGameButton"
        to="/annonce/"
        data-tour="nav-post"
        class="btn btn-sm btn-primary max-sm:btn-square"
        aria-label="Poster une annonce"
        ><i class="ph-bold ph-plus" aria-hidden="true"></i><span class="max-sm:hidden">Annonce</span></RouterLink
      >
      <ThemeToggle />
      <div
        v-if="user"
        class="dropdown dropdown-end"
        @focusin="userMenuOpen = true"
        @focusout="userMenuOpen = false"
      >
        <div
          id="userMenuTrigger"
          data-tour="nav-user"
          tabindex="0"
          role="button"
          aria-haspopup="menu"
          aria-label="Menu utilisateur"
          :aria-expanded="userMenuOpen"
          class="btn btn-ghost btn-circle avatar"
        >
          <div class="w-8 rounded-full">
            <img :alt="user.name" :src="user.avatar" />
          </div>
        </div>
        <ul
          tabindex="0"
          class="dropdown-content menu bg-base-100 text-base-content z-50 w-52 p-2"
        >
          <li class="menu-title">{{ user.name }}</li>
          <li>
            <RouterLink id="profileLink" to="/profil/"
              ><i class="ph ph-user-circle" aria-hidden="true"></i> Mon profil</RouterLink
            >
          </li>
          <li><button type="button" @click="leave">Me déconnecter</button></li>
        </ul>
      </div>
      <a
        v-else-if="session.status === 'anonymous'"
        id="loginButton"
        data-tour="nav-login"
        :href="loginUrl(route.fullPath)"
        class="btn btn-sm btn-orange"
        ><span class="max-[28rem]:hidden">Me connecter</span
        ><span class="min-[28rem]:hidden">Connexion</span></a
      >
    </template>
    <template #mobile>
      <li><RouterLink to="/annonces/" data-tour="nav-annonces">Annonces</RouterLink></li>
      <li v-for="menu in menus" :key="menu.id">
        <details>
          <summary :data-tour="`nav-${menu.id}`">{{ menu.label }}</summary>
          <ul>
            <NavEntries :entries="menu.entries" :user="user" />
          </ul>
        </details>
      </li>
      <li v-if="showsAdmin(user)">
        <details>
          <summary data-tour="nav-adminMenu" class="font-bold text-error">Admin <AdminBadge :count="adminBadge" /></summary>
          <ul>
            <template v-for="group in adminGroups" :key="group.label">
              <li class="menu-title">{{ group.label }}</li>
              <li v-for="section in group.sections" :key="section.href">
                <RouterLink :to="section.href"
                  >{{ section.label }} <AdminBadge :count="badgeCount(section.waiting, waiting.counts)"
                /></RouterLink>
              </li>
            </template>
            <li>
              <RouterLink to="/admin/"
                >Toute l'administration <i class="ph ph-arrow-right" aria-hidden="true"></i
              ></RouterLink>
            </li>
          </ul>
        </details>
      </li>
    </template>
  </ClubHeader>
</template>
