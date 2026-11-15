/**
 * Pages migrated to the Vue front. Flask serves the shell for exactly these
 * paths (`FRONT_PATHS` in qm/views/front.py, kept in sync by
 * tests/views/test_front.py): same URLs as the Jinja pages they replace.
 * A path parameter is `:name(\\d+)` here and `<int:name>` there.
 */

import type { RouteRecordRaw } from "vue-router";

const GamesPage = () => import("./pages/GamesPage.vue");
const GameFormPage = () => import("./pages/GameFormPage.vue");

export const routes: RouteRecordRaw[] = [
  {
    path: "/",
    name: "dashboard",
    component: () => import("./pages/DashboardPage.vue"),
    meta: { title: "Tableau de bord" },
  },
  {
    path: "/annonces/",
    name: "games",
    component: GamesPage,
    meta: { title: "Annonces", gameList: "all" },
  },
  {
    path: "/annonces/evenement/:id(\\d+)/",
    name: "event-games",
    component: GamesPage,
    // Replaced by "Annonces – <event>" once loaded.
    meta: { title: "Annonces", gameList: "event" },
  },
  {
    path: "/annonce/",
    name: "new-game",
    component: GameFormPage,
    meta: { title: "Nouvelle annonce", requiresAuth: true, gameForm: "new" },
  },
  {
    path: "/annonces/:slug/editer/",
    name: "edit-game",
    component: GameFormPage,
    meta: { title: "Éditer l'annonce", requiresAuth: true, gameForm: "edit" },
  },
  {
    path: "/annonces/:slug/cloner/",
    name: "clone-game",
    component: GameFormPage,
    meta: { title: "Cloner l'annonce", requiresAuth: true, gameForm: "clone" },
  },
  {
    path: "/annonces/:slug/brancher/",
    name: "branch-game",
    component: GameFormPage,
    meta: { title: "One-shot ponctuel", requiresAuth: true, gameForm: "branch" },
  },
  {
    path: "/annonces/:slug/",
    name: "game",
    component: () => import("./pages/GamePage.vue"),
    // Replaced by the game's name once loaded.
    meta: { title: "Annonce" },
  },
  {
    path: "/mes_annonces/",
    name: "my-gm-games",
    component: GamesPage,
    meta: { title: "Mes annonces", requiresAuth: true, gameList: "gm" },
  },
  {
    path: "/mes_parties/",
    name: "my-games",
    component: GamesPage,
    meta: { title: "Mes parties en cours", requiresAuth: true, gameList: "player" },
  },
  {
    path: "/preferences/",
    name: "preferences",
    component: () => import("./pages/PreferencesPage.vue"),
    meta: { title: "Mes préférences", requiresAuth: true },
  },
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
