/**
 * Pages migrated to the Vue front. Flask serves the shell for exactly these
 * paths (`FRONT_PATHS` in qm/views/front.py, kept in sync by
 * tests/views/test_front.py): same URLs as the Jinja pages they replace.
 */

import type { RouteRecordRaw } from "vue-router";

export const routes: RouteRecordRaw[] = [
  {
    path: "/badges/classement/",
    name: "leaderboard",
    component: () => import("./pages/LeaderboardPage.vue"),
    meta: { title: "Classement des badges" },
  },
];

/** Paths the router handles: links to them stay in the app. */
export const frontPaths: ReadonlySet<string> = new Set(routes.map((route) => route.path));
