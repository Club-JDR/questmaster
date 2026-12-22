/**
 * QuestMaster's pages. Game URLs live in Discord embeds and bookmarks: a path
 * never changes without a redirect. `/calendrier/widget/` is not here: it is a
 * standalone page (`calendrier/widget/index.html`).
 */

import type { RouteRecordRaw } from "vue-router";

const GamesPage = () => import("./pages/GamesPage.vue");
const GameFormPage = () => import("./pages/GameFormPage.vue");
const ProfilePage = () => import("./pages/ProfilePage.vue");
const SystemFormPage = () => import("./pages/admin/SystemFormPage.vue");
const TodoTemplateFormPage = () => import("./pages/admin/TodoTemplateFormPage.vue");
const VttFormPage = () => import("./pages/admin/VttFormPage.vue");
const SpecialEventFormPage = () => import("./pages/admin/SpecialEventFormPage.vue");
const GratitudeCampaignFormPage = () => import("./pages/admin/GratitudeCampaignFormPage.vue");
const TrophyFormPage = () => import("./pages/admin/TrophyFormPage.vue");
const CategoryFormPage = () => import("./pages/admin/CategoryFormPage.vue");
const DiscordMessageFormPage = () => import("./pages/admin/DiscordMessageFormPage.vue");
const SiteContentFormPage = () => import("./pages/admin/SiteContentFormPage.vue");
const SitePostTemplateFormPage = () => import("./pages/admin/SitePostTemplateFormPage.vue");
const HelpArticleFormPage = () => import("./pages/admin/HelpArticleFormPage.vue");
const RulesPage = () => import("./pages/RulesPage.vue");
const RulesAdminPage = () => import("./pages/admin/RulesAdminPage.vue");
const RuleArticleFormPage = () => import("./pages/admin/RuleArticleFormPage.vue");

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
    meta: { title: "Annonces" },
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
    path: "/adherer/",
    name: "membership",
    component: () => import("./pages/MembershipPage.vue"),
    meta: { title: "Adhérer au club", requiresAuth: true },
  },
  {
    path: "/adherer/merci/",
    name: "membership-return",
    component: () => import("./pages/MembershipReturnPage.vue"),
    meta: { title: "Adhésion", requiresAuth: true },
  },
  {
    path: "/preferences/",
    // The preferences joined the profile (old bookmarks); its first section was the play wishes.
    redirect: ({ query }) => ({ path: "/profil/", query: { ...query, onglet: query.onglet ?? "envies" } }),
  },
  {
    path: "/profil/",
    name: "my-profile",
    component: ProfilePage,
    meta: { title: "Mon profil", requiresAuth: true },
  },
  {
    path: String.raw`/lettres/:id(\d+)/`,
    name: "gratitude",
    component: () => import("./pages/GratitudePage.vue"),
    // Replaced by the campaign's name once loaded.
    meta: { title: "Lettres de gratitude", requiresAuth: true },
  },
  {
    path: String.raw`/membres/:id(\d+)/`,
    name: "member",
    component: ProfilePage,
    // Replaced by the member's name once loaded.
    meta: { title: "Profil", requiresAuth: true },
  },
  // The badges page became the profile (old Discord links: `?user_id=`).
  {
    path: "/badges/",
    redirect: (to) => {
      // A redirect keeps the query: `user_id` goes, it is in the path now.
      const { user_id: id, ...query } = to.query;
      const path = typeof id === "string" && /^\d+$/.test(id) ? `/membres/${id}/` : "/profil/";
      return { path, query };
    },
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
    path: "/stats/reseau/",
    name: "club-network",
    component: () => import("./pages/NetworkPage.vue"),
    meta: { title: "Réseau du club", requiresAuth: true },
  },
  {
    path: "/systemes/",
    name: "systems",
    component: () => import("./pages/SystemsPage.vue"),
    meta: { title: "Systèmes" },
  },
  {
    path: String.raw`/systemes/:id(\d+)/`,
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
  {
    path: "/reglement/",
    name: "rules",
    component: RulesPage,
    meta: { title: "Règlement", rulesDocument: "general" },
  },
  {
    path: "/reglement/mj/",
    name: "rules-gm",
    component: RulesPage,
    meta: { title: "Règlement des MJ", rulesDocument: "gm" },
  },
  {
    path: "/aide/commandes-discord/",
    name: "discord-commands",
    component: () => import("./pages/DiscordCommandsPage.vue"),
    meta: { title: "Commandes Discord" },
  },
  {
    path: "/aide/visites/",
    name: "help-tours",
    component: () => import("./pages/HelpToursPage.vue"),
    meta: { title: "Visites guidées" },
  },
  {
    path: "/aide/",
    name: "help",
    component: () => import("./pages/HelpPage.vue"),
    meta: { title: "Centre d'aide" },
  },
  {
    // An article's title comes with it (HelpArticlePage sets the tab's).
    path: "/aide/:slug/",
    name: "help-article",
    component: () => import("./pages/HelpArticlePage.vue"),
    meta: { title: "Aide" },
  },
  // ── Admin (in the admin shell, `meta.admin`) ──
  {
    path: "/admin/",
    name: "admin",
    component: () => import("./pages/admin/AdminIndexPage.vue"),
    meta: { title: "Admin", requiresAuth: true, admin: "panel" },
  },
  {
    path: "/admin/systems/",
    name: "admin-systems",
    component: () => import("./pages/admin/SystemsAdminPage.vue"),
    meta: { title: "Systèmes – Admin", requiresAuth: true, admin: { permission: "system.manage" } },
  },
  {
    path: "/admin/systems/new",
    name: "admin-new-system",
    component: SystemFormPage,
    meta: { title: "Nouveau système – Admin", requiresAuth: true, admin: { permission: "system.manage" } },
  },
  {
    path: String.raw`/admin/systems/:id(\d+)/edit`,
    name: "admin-edit-system",
    component: SystemFormPage,
    meta: { title: "Système – Admin", requiresAuth: true, admin: { permission: "system.manage" } },
  },
  {
    path: "/admin/vtts/",
    name: "admin-vtts",
    component: () => import("./pages/admin/VttsAdminPage.vue"),
    meta: { title: "VTTs – Admin", requiresAuth: true, admin: { permission: "vtt.manage" } },
  },
  {
    path: "/admin/vtts/new",
    name: "admin-new-vtt",
    component: VttFormPage,
    meta: { title: "Nouveau VTT – Admin", requiresAuth: true, admin: { permission: "vtt.manage" } },
  },
  {
    path: String.raw`/admin/vtts/:id(\d+)/edit`,
    name: "admin-edit-vtt",
    component: VttFormPage,
    meta: { title: "VTT – Admin", requiresAuth: true, admin: { permission: "vtt.manage" } },
  },
  {
    path: "/admin/todo/",
    name: "admin-todo",
    component: () => import("./pages/admin/TodosAdminPage.vue"),
    meta: { title: "À faire – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/decisions/",
    name: "admin-decisions",
    component: () => import("./pages/admin/DecisionsAdminPage.vue"),
    meta: { title: "Décisions – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/projets/",
    name: "admin-projects",
    component: () => import("./pages/admin/ProjectsAdminPage.vue"),
    meta: { title: "Projets – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/projets/statistiques/",
    name: "admin-project-stats",
    component: () => import("./pages/admin/ProjectStatsAdminPage.vue"),
    meta: { title: "Statistiques des projets – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/todo/modeles/",
    name: "admin-todo-templates",
    component: () => import("./pages/admin/TodoTemplatesAdminPage.vue"),
    meta: { title: "Modèles de tâches – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/todo/modeles/new",
    name: "admin-new-todo-template",
    component: TodoTemplateFormPage,
    meta: { title: "Nouveau modèle de tâche – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: String.raw`/admin/todo/modeles/:id(\d+)/edit`,
    name: "admin-edit-todo-template",
    component: TodoTemplateFormPage,
    meta: { title: "Modèle de tâche – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/gratitude/",
    name: "admin-gratitude",
    component: () => import("./pages/admin/GratitudeCampaignsAdminPage.vue"),
    meta: { title: "Lettres de gratitude – Admin", requiresAuth: true, admin: { permission: "gratitude.manage" } },
  },
  {
    path: "/admin/gratitude/new",
    name: "admin-new-gratitude",
    component: GratitudeCampaignFormPage,
    meta: { title: "Nouvelle campagne de lettres – Admin", requiresAuth: true, admin: { permission: "gratitude.manage" } },
  },
  {
    path: String.raw`/admin/gratitude/:id(\d+)/edit`,
    name: "admin-edit-gratitude",
    component: GratitudeCampaignFormPage,
    meta: { title: "Campagne de lettres – Admin", requiresAuth: true, admin: { permission: "gratitude.manage" } },
  },
  {
    path: String.raw`/admin/gratitude/:id(\d+)/letters`,
    name: "admin-gratitude-letters",
    component: () => import("./pages/admin/GratitudeLettersAdminPage.vue"),
    meta: { title: "Lettres de la campagne – Admin", requiresAuth: true, admin: { permission: "gratitude.manage" } },
  },
  {
    path: "/admin/special-events/",
    name: "admin-special-events",
    component: () => import("./pages/admin/SpecialEventsAdminPage.vue"),
    meta: { title: "Événements – Admin", requiresAuth: true, admin: { permission: "special_event.manage" } },
  },
  {
    path: "/admin/special-events/new",
    name: "admin-new-special-event",
    component: SpecialEventFormPage,
    meta: {
      title: "Nouvel événement – Admin",
      requiresAuth: true,
      admin: { permission: "special_event.manage" },
    },
  },
  {
    path: String.raw`/admin/special-events/:id(\d+)/edit`,
    name: "admin-edit-special-event",
    component: SpecialEventFormPage,
    meta: { title: "Événement – Admin", requiresAuth: true, admin: { permission: "special_event.manage" } },
  },
  {
    path: String.raw`/admin/special-events/:id(\d+)/games`,
    name: "admin-special-event-games",
    component: () => import("./pages/admin/SpecialEventGamesPage.vue"),
    meta: {
      title: "Annonces de l'événement – Admin",
      requiresAuth: true,
      admin: { permission: "special_event.manage" },
    },
  },
  {
    path: "/admin/trophies/",
    name: "admin-trophies",
    component: () => import("./pages/admin/TrophiesAdminPage.vue"),
    meta: { title: "Badges – Admin", requiresAuth: true, admin: { permission: "trophy.manage" } },
  },
  {
    path: "/admin/trophies/new",
    name: "admin-new-trophy",
    component: TrophyFormPage,
    meta: { title: "Nouveau badge – Admin", requiresAuth: true, admin: { permission: "trophy.manage" } },
  },
  {
    path: String.raw`/admin/trophies/:id(\d+)/edit`,
    name: "admin-edit-trophy",
    component: TrophyFormPage,
    meta: { title: "Badge – Admin", requiresAuth: true, admin: { permission: "trophy.manage" } },
  },
  {
    path: String.raw`/admin/users/:id(\d+)/trophies`,
    name: "admin-user-trophies",
    component: () => import("./pages/admin/UserTrophiesAdminPage.vue"),
    meta: { title: "Badges d'un membre – Admin", requiresAuth: true, admin: { permission: "trophy.manage" } },
  },
  {
    path: "/admin/game-events/",
    name: "admin-game-events",
    component: () => import("./pages/admin/GameEventsAdminPage.vue"),
    meta: { title: "Audit des annonces – Admin", requiresAuth: true, admin: { permission: "game_event.view" } },
  },
  {
    path: "/admin/app-logs/",
    name: "admin-app-logs",
    component: () => import("./pages/admin/AppLogsAdminPage.vue"),
    meta: { title: "Journaux applicatifs – Admin", requiresAuth: true, admin: { permission: "app_log.view" } },
  },
  {
    path: "/admin/discord/tasks/",
    name: "admin-discord-tasks",
    component: () => import("./pages/admin/DiscordTasksAdminPage.vue"),
    meta: { title: "File d'envoi Discord – Admin", requiresAuth: true, admin: { permission: "discord_task.manage" } },
  },
  {
    path: "/admin/channels/",
    name: "admin-channels",
    component: () => import("./pages/admin/CategoriesAdminPage.vue"),
    meta: { title: "Catégories (salons) – Admin", requiresAuth: true, admin: { permission: "channel.manage" } },
  },
  {
    path: "/admin/channels/new",
    name: "admin-new-channel",
    component: CategoryFormPage,
    meta: { title: "Nouvelle catégorie – Admin", requiresAuth: true, admin: { permission: "channel.manage" } },
  },
  {
    path: String.raw`/admin/channels/:id(\d+)/edit`,
    name: "admin-edit-channel",
    component: CategoryFormPage,
    meta: { title: "Catégorie – Admin", requiresAuth: true, admin: { permission: "channel.manage" } },
  },
  {
    path: "/admin/permissions/",
    name: "admin-permissions",
    component: () => import("./pages/admin/PermissionsAdminPage.vue"),
    meta: { title: "Permissions – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/settings/",
    name: "admin-settings",
    component: () => import("./pages/admin/SettingsAdminPage.vue"),
    meta: { title: "Paramètres – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/users/",
    name: "admin-users",
    component: () => import("./pages/admin/UsersAdminPage.vue"),
    meta: { title: "Utilisateurs – Admin", requiresAuth: true, admin: { permission: "users.view" } },
  },
  {
    path: String.raw`/admin/users/:id(\d+)/edit`,
    name: "admin-edit-user",
    component: () => import("./pages/admin/UserFormPage.vue"),
    meta: { title: "Utilisateur – Admin", requiresAuth: true, admin: { permission: "users.view" } },
  },
  {
    path: String.raw`/admin/users/:id(\d+)/games`,
    name: "admin-user-games",
    component: () => import("./pages/admin/UserGamesAdminPage.vue"),
    meta: { title: "Annonces d'un utilisateur – Admin", requiresAuth: true, admin: { permission: "users.view" } },
  },
  {
    path: "/admin/memberships/",
    name: "admin-memberships",
    component: () => import("./pages/admin/MembershipsAdminPage.vue"),
    meta: { title: "Adhésions – Admin", requiresAuth: true, admin: { permission: "membership.view" } },
  },
  {
    path: "/admin/infractions/",
    name: "admin-infractions",
    component: () => import("./pages/admin/ModerationAdminPage.vue"),
    meta: { title: "Modération – Admin", requiresAuth: true, admin: { permission: "moderation.manage" } },
  },
  {
    path: String.raw`/admin/infractions/user/:id(\d+)`,
    name: "admin-user-infractions",
    component: () => import("./pages/admin/UserInfractionsPage.vue"),
    meta: { title: "Infractions d'un utilisateur – Admin", requiresAuth: true, admin: { permission: "moderation.manage" } },
  },
  {
    path: String.raw`/admin/infractions/:id(\d+)/edit`,
    name: "admin-edit-infraction",
    component: () => import("./pages/admin/InfractionFormPage.vue"),
    meta: { title: "Infraction – Admin", requiresAuth: true, admin: { permission: "moderation.manage" } },
  },
  {
    path: "/admin/discord/",
    name: "admin-discord-messages",
    component: () => import("./pages/admin/DiscordMessagesAdminPage.vue"),
    meta: { title: "Messages Discord – Admin", requiresAuth: true, admin: { permission: "discord.send" } },
  },
  {
    path: "/admin/discord/compose",
    name: "admin-compose-discord-message",
    component: DiscordMessageFormPage,
    meta: { title: "Composer un message – Admin", requiresAuth: true, admin: { permission: "discord.send" } },
  },
  {
    path: String.raw`/admin/discord/:id(\d+)/edit`,
    name: "admin-edit-discord-message",
    component: DiscordMessageFormPage,
    meta: { title: "Message Discord – Admin", requiresAuth: true, admin: { permission: "discord.send" } },
  },
  {
    path: "/admin/discord/channels/new",
    name: "admin-new-post-channel",
    component: () => import("./pages/admin/PostChannelFormPage.vue"),
    meta: { title: "Nouveau salon de publication – Admin", requiresAuth: true, admin: { permission: "discord.send" } },
  },
  {
    path: "/admin/games/",
    name: "admin-games",
    component: () => import("./pages/admin/GamesAdminPage.vue"),
    meta: { title: "Annonces – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: String.raw`/admin/games/:id(\d+)/edit`,
    name: "admin-edit-game",
    component: () => import("./pages/admin/AdminGameFormPage.vue"),
    meta: { title: "Annonce – Admin", requiresAuth: true, admin: { permission: null } },
  },
  {
    path: "/admin/site/home/",
    name: "admin-site-home",
    component: () => import("./pages/admin/SiteHomePage.vue"),
    meta: { title: "Accueil du site – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/pages/",
    name: "admin-site-pages",
    component: () => import("./pages/admin/SitePagesAdminPage.vue"),
    meta: { title: "Pages du site – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/pages/new",
    name: "admin-new-site-page",
    component: SiteContentFormPage,
    meta: { title: "Nouvelle page – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: String.raw`/admin/site/pages/:id(\d+)/edit`,
    name: "admin-edit-site-page",
    component: SiteContentFormPage,
    meta: { title: "Page du site – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/posts/",
    name: "admin-site-posts",
    component: () => import("./pages/admin/SitePostsAdminPage.vue"),
    meta: { title: "Actualités du site – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/posts/new",
    name: "admin-new-site-post",
    component: SiteContentFormPage,
    meta: { title: "Nouvelle actualité – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: String.raw`/admin/site/posts/:id(\d+)/edit`,
    name: "admin-edit-site-post",
    component: SiteContentFormPage,
    meta: { title: "Actualité – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/templates/",
    name: "admin-site-post-templates",
    component: () => import("./pages/admin/SitePostTemplatesAdminPage.vue"),
    meta: { title: "Modèles d'actualités – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/templates/new",
    name: "admin-new-site-post-template",
    component: SitePostTemplateFormPage,
    meta: { title: "Nouveau modèle d'actualité – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: String.raw`/admin/site/templates/:id(\d+)/edit`,
    name: "admin-edit-site-post-template",
    component: SitePostTemplateFormPage,
    meta: { title: "Modèle d'actualité – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/site/redirects/",
    name: "admin-site-redirects",
    component: () => import("./pages/admin/SiteRedirectsAdminPage.vue"),
    meta: { title: "Redirections du site – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/aide/",
    name: "admin-help",
    component: () => import("./pages/admin/HelpArticlesAdminPage.vue"),
    meta: { title: "Aide – Admin", requiresAuth: true, admin: { permission: "help.manage" } },
  },
  {
    path: "/admin/aide/new",
    name: "admin-new-help-article",
    component: HelpArticleFormPage,
    meta: { title: "Nouvelle question – Admin", requiresAuth: true, admin: { permission: "help.manage" } },
  },
  {
    path: String.raw`/admin/aide/:id(\d+)/edit`,
    name: "admin-edit-help-article",
    component: HelpArticleFormPage,
    meta: { title: "Article de l'aide – Admin", requiresAuth: true, admin: { permission: "help.manage" } },
  },
  {
    path: "/admin/aide/recherche/",
    name: "admin-help-search",
    component: () => import("./pages/admin/HelpSearchAdminPage.vue"),
    meta: { title: "Recherche de l'aide – Admin", requiresAuth: true, admin: { permission: "help.manage" } },
  },
  {
    path: "/admin/reglement/",
    name: "admin-rules",
    component: RulesAdminPage,
    meta: { title: "Règlement – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "general" },
  },
  {
    path: "/admin/reglement/new",
    name: "admin-rules-new",
    component: RuleArticleFormPage,
    meta: { title: "Nouvel article – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "general" },
  },
  {
    path: String.raw`/admin/reglement/:id(\d+)/edit`,
    name: "admin-rules-edit",
    component: RuleArticleFormPage,
    meta: { title: "Article du règlement – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "general" },
  },
  {
    path: "/admin/reglement/mj/",
    name: "admin-rules-gm",
    component: RulesAdminPage,
    meta: { title: "Règlement des MJ – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "gm" },
  },
  {
    path: "/admin/reglement/mj/new",
    name: "admin-rules-gm-new",
    component: RuleArticleFormPage,
    meta: { title: "Nouvel article – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "gm" },
  },
  {
    path: String.raw`/admin/reglement/mj/:id(\d+)/edit`,
    name: "admin-rules-gm-edit",
    component: RuleArticleFormPage,
    meta: { title: "Article du règlement – Admin", requiresAuth: true, admin: { permission: "rules.manage" }, rulesDocument: "gm" },
  },
  {
    path: "/admin/media/",
    name: "admin-media",
    component: () => import("./pages/admin/MediaAdminPage.vue"),
    meta: { title: "Médiathèque – Admin", requiresAuth: true, admin: { permission: "media.upload" } },
  },
  {
    path: String.raw`/admin/media/:id(\d+)/edit`,
    name: "admin-edit-media",
    component: () => import("./pages/admin/MediaFormPage.vue"),
    meta: { title: "Média – Admin", requiresAuth: true, admin: { permission: "media.upload" } },
  },
  {
    path: "/admin/charte/",
    name: "admin-charte",
    component: () => import("./pages/admin/CharteAdminPage.vue"),
    meta: { title: "Charte graphique – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/admin/charte/erreurs/",
    name: "admin-charte-errors",
    component: () => import("./pages/admin/ErrorPagesAdminPage.vue"),
    meta: { title: "Pages d'erreur – Admin", requiresAuth: true, admin: { permission: "site.edit" } },
  },
  {
    path: "/:pathMatch(.*)*",
    name: "not-found",
    component: () => import("./pages/NotFoundPage.vue"),
    meta: { title: "Page introuvable" },
  },
];
