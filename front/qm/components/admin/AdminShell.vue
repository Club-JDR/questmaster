<script setup lang="ts">
/**
 * The admin layout: the sidebar of the sections the user
 * may open, and the page. The page is only rendered once the session is known
 * and lets the user in (`meta.admin`), so a refused page never calls the API;
 * the API checks every call again.
 */
import { computed, defineAsyncComponent } from "vue";
import { useRoute } from "vue-router";

import type { Schemas } from "@shared/api/client";
import ErrorState from "@shared/components/ErrorState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useSession } from "@shared/composables/useSession";

import { activeSection, mayOpenPage, visibleGroups } from "../../admin/sections";
import AdminSectionLink from "./AdminSectionLink.vue";

// Out of the first load (this shell is in it).
const SkeletonTable = defineAsyncComponent(() => import("@shared/components/SkeletonTable.vue"));

const route = useRoute();
const { session } = useSession();

const user = computed(() => session.user as Schemas["User"] | null);
const allowed = computed(() => !!route.meta.admin && mayOpenPage(user.value, route.meta.admin));
const groups = computed(() => visibleGroups(user.value));
const active = computed(() => activeSection(route.path));
</script>

<template>
  <LoadStatus v-if="session.status === 'loading'" state="loading">
    <!-- The layout below: the sidebar, then a list page. -->
    <template #skeleton>
      <div class="flex flex-col lg:flex-row gap-4">
        <div class="lg:w-64 flex-shrink-0 card bg-base-100">
          <div class="p-2 space-y-3">
            <div v-for="index in 14" :key="index" class="skeleton h-5" :class="index % 5 === 1 ? 'w-28' : 'w-40'"></div>
          </div>
        </div>
        <div class="flex-1 min-w-0 space-y-4">
          <div class="skeleton h-9 w-64 max-w-full"></div>
          <SkeletonTable />
        </div>
      </div>
    </template>
  </LoadStatus>
  <ErrorState
    v-else-if="!allowed"
    kind="forbidden"
    message="Il faudrait une autre clé : cette page d'administration n'est pas ouverte à votre compte."
    document-title="Accès refusé"
  />
  <div v-else class="flex flex-col lg:flex-row gap-4">
    <nav class="lg:w-64 flex-shrink-0" aria-label="Administration">
      <div class="card glass-nav bg-base-100 lg:sticky lg:top-24">
        <ul class="menu w-full">
          <li class="menu-title flex-row items-center gap-2">
            <i class="ph ph-gear" aria-hidden="true"></i> Administration
          </li>
          <li>
            <AdminSectionLink href="/admin/" :current="route.path === '/admin/'">
              <i class="ph ph-gauge" aria-hidden="true"></i> Tableau de bord
            </AdminSectionLink>
          </li>
          <template v-for="group in groups" :key="group.label">
            <li class="menu-title flex-row items-center gap-2 mt-2">
              <i class="ph" :class="group.icon" aria-hidden="true"></i> {{ group.label }}
            </li>
            <li v-for="section in group.sections" :key="section.href">
              <AdminSectionLink :href="section.href" :current="active === section.href">
                <i class="ph" :class="section.icon" aria-hidden="true"></i> {{ section.label }}
              </AdminSectionLink>
            </li>
          </template>
        </ul>
      </div>
    </nav>
    <section class="flex-1 min-w-0">
      <slot></slot>
    </section>
  </div>
</template>
