<script setup lang="ts">
/**
 * The admin layout: the sidebar of the sections the user
 * may open, and the page. The page is only rendered once the session is known
 * and lets the user in (`meta.admin`), so a refused page never calls the API;
 * the API checks every call again.
 *
 * Each group's title stands out from its links. Below `lg`, where the sidebar
 * sits above the page, a group is a disclosure: only « Tâches courantes » and
 * the current page's group are open, a closed one shows what waits in it. The
 * badges come from `/admin/waiting/`, refreshed on each admin page.
 */
import { computed, defineAsyncComponent, provide, reactive, ref, watch } from "vue";
import { useRoute } from "vue-router";

import type { Schemas } from "@shared/api/client";
import ErrorState from "@shared/components/ErrorState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useSession } from "@shared/composables/useSession";
import { PAGE_HELP } from "@shared/pageHelp";

import { activeSection, helpOf, mayOpenPage, visibleGroups, type AdminGroup } from "../../admin/sections";
import { badgeCount, refreshWaiting, waiting } from "../../admin/waiting";
import AdminBadge from "./AdminBadge.vue";
import AdminSectionLink from "./AdminSectionLink.vue";

// Out of the first load (this shell is in it).
const SkeletonTable = defineAsyncComponent(() => import("@shared/components/SkeletonTable.vue"));

/** The group open on small screens whatever the page. */
const ALWAYS_OPEN = "Tâches courantes";

const route = useRoute();
const { session } = useSession();

const user = computed(() => session.user as Schemas["User"] | null);
const allowed = computed(() => !!route.meta.admin && mayOpenPage(user.value, route.meta.admin));
const groups = computed(() => visibleGroups(user.value));
const active = computed(() => activeSection(route.path));
// The page's « Aide »: beside its tour's button when it has one, else in its title row.
provide(PAGE_HELP, { href: computed(() => helpOf(route.path)), tours: ref(0) });

const open = reactive(new Set<string>([ALWAYS_OPEN]));
const isOpen = (group: AdminGroup) => open.has(group.label);
function toggle(group: AdminGroup): void {
  if (open.has(group.label)) open.delete(group.label);
  else open.add(group.label);
}
const groupBadge = (group: AdminGroup) =>
  badgeCount(
    group.sections.flatMap((section) => section.waiting ?? []),
    waiting.counts,
  );

// The current page's group opens; the counts follow the admin's work.
watch(
  [active, groups],
  () => {
    const current = groups.value.find((group) => group.sections.some((section) => section.href === active.value));
    if (current) open.add(current.label);
  },
  { immediate: true },
);
watch(
  [() => route.path, allowed],
  () => {
    if (allowed.value) void refreshWaiting();
  },
  { immediate: true },
);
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
    <nav class="lg:w-64 flex-shrink-0" aria-label="Administration" data-tour="admin-sidebar">
      <div class="card glass-nav bg-base-100 lg:sticky lg:top-24">
        <ul class="menu w-full">
          <li>
            <AdminSectionLink href="/admin/" :current="route.path === '/admin/'">
              <i class="ph ph-gauge" aria-hidden="true"></i> Tableau de bord
            </AdminSectionLink>
          </li>
          <li
            v-for="(group, index) in groups"
            :key="group.label"
            class="admin-group mt-2 border-t border-base-300 pt-2"
            :data-tour="group.label === ALWAYS_OPEN ? 'admin-daily' : undefined"
          >
            <span class="menu-title admin-group-title flex max-lg:hidden">
              <i class="ph text-base" :class="group.icon" aria-hidden="true"></i> {{ group.label }}
            </span>
            <button
              type="button"
              class="admin-group-title flex lg:hidden"
              :aria-expanded="isOpen(group)"
              :aria-controls="`admin-group-${index}`"
              @click="toggle(group)"
            >
              <i class="ph text-base" :class="group.icon" aria-hidden="true"></i> {{ group.label }}
              <AdminBadge v-if="!isOpen(group)" :count="groupBadge(group)" />
              <i
                class="ph ph-caret-down ms-auto transition-transform motion-reduce:transition-none"
                :class="{ 'rotate-180': isOpen(group) }"
                aria-hidden="true"
              ></i>
            </button>
            <ul :id="`admin-group-${index}`" :class="{ 'max-lg:hidden': !isOpen(group) }">
              <li v-for="section in group.sections" :key="section.href">
                <AdminSectionLink :href="section.href" :current="active === section.href">
                  <i class="ph" :class="section.icon" aria-hidden="true"></i> {{ section.label }}
                  <AdminBadge :count="badgeCount(section.waiting, waiting.counts)" />
                </AdminSectionLink>
              </li>
            </ul>
          </li>
        </ul>
      </div>
    </nav>
    <section class="flex-1 min-w-0">
      <slot></slot>
    </section>
  </div>
</template>

<style scoped>
/* A group's title: bolder than its links and not one of them (full base-content, beyond the /70 floor).
   No `display` here: unlayered, it would beat the `lg:hidden` / `max-lg:hidden` utilities. */
.admin-group-title {
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  padding: 0.25rem 0.75rem;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--color-base-content);
}
</style>
