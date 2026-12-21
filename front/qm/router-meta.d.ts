import "vue-router";

import type { AdminAccess } from "./admin/access";
import type { GameFormMode } from "./gameForm";

declare module "vue-router" {
  interface RouteMeta {
    /** The page's `<title>` ("QuestMaster - <title>") and route announcement. */
    title?: string;
    /** Members only: anonymous visitors go to the login page (`requireLogin`). */
    requiresAuth?: boolean;
    /** Which game form the page shows (`GameFormPage`). */
    gameForm?: GameFormMode;
    /** An admin page, shown in the admin shell to whom may open it (`AdminShell`). */
    admin?: AdminAccess;
    /** Which rules the page shows or edits (`RulesPage`, the rules' admin pages). */
    rulesDocument?: "general" | "gm";
  }
}
