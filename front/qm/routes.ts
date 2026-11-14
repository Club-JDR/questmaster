/**
 * Pages migrated to the Vue front. Flask serves the shell for exactly these
 * paths (`FRONT_PATHS` in qm/views/front.py, kept in sync by
 * tests/views/test_front.py): same URLs as the Jinja pages they replace.
 * A path parameter is `:name(\\d+)` here and `<int:name>` there.
 */

import type { RouteRecordRaw } from "vue-router";

export const routes: RouteRecordRaw[] = [
  {
    path: "/badges/",
    name: "badges",
    component: () => import("./pages/BadgesPage.vue"),
    meta: { title: "Badges", requiresAuth: true },
  },
  {
    path: "/badges/classement/",
    name: "leaderboard",
    component: () => import("./pages/LeaderboardPage.vue"),
    meta: { title: "Classement des badges" },
  },
  {
    path: "/calendrier/",
    name: "calendar",
    component: () => import("./pages/CalendarPage.vue"),
    meta: { title: "Calendrier" },
  },
  {
    path: "/stats/",
    name: "stats",
    component: () => import("./pages/StatsPage.vue"),
    meta: { title: "Statistiques" },
  },
  {
    path: "/systemes/",
    name: "systems",
    component: () => import("./pages/SystemsPage.vue"),
    meta: { title: "Systèmes" },
  },
  {
    path: "/systemes/:id(\\d+)/",
    name: "system",
    component: () => import("./pages/SystemPage.vue"),
    // Replaced by the system's name once loaded.
    meta: { title: "Système" },
  },
  {
    path: "/vtts/",
    name: "vtts",
    component: () => import("./pages/VttsPage.vue"),
    meta: { title: "Virtual TableTops" },
  },
];

/** Paths the router handles: links to them stay in the app. */
export const frontPaths: ReadonlySet<string> = new Set(routes.map((route) => route.path));
