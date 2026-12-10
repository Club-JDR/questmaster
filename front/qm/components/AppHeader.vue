<script setup lang="ts">
/**
 * QuestMaster's header: the club header with the "Annonces" link and the
 * app's menus, the quick search, "+ Annonce" (GMs who may post), the theme
 * toggle and the user menu.
 */
import { computed, ref } from "vue";
import { RouterLink, useRoute } from "vue-router";

import type { Schemas } from "@shared/api/client";
import ClubHeader from "@shared/components/ClubHeader.vue";
import { loginUrl, logout, useSession } from "@shared/composables/useSession";

import { visibleGroups } from "../admin/sections";
import { closeDrafts } from "../gameDraft";
import { buildMenus, mayPost, showsAdmin } from "../navigation";
import { mayLeave } from "../unsaved";
import NavEntries from "./NavEntries.vue";
import PowerBar from "./PowerBar.vue";
import ThemeToggle from "./ThemeToggle.vue";

const route = useRoute();
const { session } = useSession();
const user = computed(() => session.user as Schemas["User"] | null);

const menus = buildMenus();
// The admin sections the user may open (the admin shell's sidebar).
const adminGroups = computed(() => visibleGroups(user.value));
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
        <details>
          <summary id="adminMenu" class="font-bold text-error">Admin</summary>
          <ul class="bg-base-100 text-base-content z-50 w-64 p-2 max-h-[80vh] overflow-y-auto flex-nowrap">
            <li><RouterLink to="/admin/">Tableau de bord</RouterLink></li>
            <template v-for="group in adminGroups" :key="group.label">
              <li class="menu-title">{{ group.label }}</li>
              <li v-for="section in group.sections" :key="section.href">
                <RouterLink :to="section.href">{{ section.label }}</RouterLink>
              </li>
            </template>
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
          <li>
            <RouterLink id="preferencesLink" to="/preferences/"
              ><i class="ph ph-sliders-horizontal" aria-hidden="true"></i> Mes préférences</RouterLink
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
          <summary class="font-bold text-error">Admin</summary>
          <ul>
            <li><RouterLink to="/admin/">Tableau de bord</RouterLink></li>
            <template v-for="group in adminGroups" :key="group.label">
              <li class="menu-title">{{ group.label }}</li>
              <li v-for="section in group.sections" :key="section.href">
                <RouterLink :to="section.href">{{ section.label }}</RouterLink>
              </li>
            </template>
          </ul>
        </details>
      </li>
    </template>
  </ClubHeader>
</template>
