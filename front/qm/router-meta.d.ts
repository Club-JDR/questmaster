import "vue-router";

declare module "vue-router" {
  interface RouteMeta {
    /** The page's `<title>` ("QuestMaster - <title>") and route announcement. */
    title?: string;
    /** Members only: anonymous visitors go to the login page (`requireLogin`). */
    requiresAuth?: boolean;
  }
}
