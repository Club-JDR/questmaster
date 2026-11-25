/**
 * The session ending while a page is open: refused by the API (revoked, player
 * role lost), logged out or swapped (view-as) in another tab. A members' page goes
 * to the login, which comes back to it; a public one stays, as a visitor sees it.
 * A swap starts over from the dashboard, as the tab that asked for it.
 */

import type { Router } from "vue-router";

import { AFTER_SWAP, loginUrl, onSessionEnd } from "@shared/composables/useSession";

import { clearCache } from "@shared/resourceCache";

import { flashNow } from "./flash";
import { closeDrafts } from "./gameDraft";

export const SESSION_LOST = "Votre session a pris fin. Reconnectez-vous pour continuer.";

/** How to leave the page (full loads: every page state is the member's). */
export interface Leave {
  to: (url: string) => void;
  reload: () => void;
}

const BROWSER: Leave = {
  to: (url) => window.location.assign(url),
  reload: () => window.location.reload(),
};

/**
 * Leave or adapt the current page when the session ends.
 *
 * @param router - The app's router.
 * @param leave - Leaves the page (the default navigates).
 * @returns Stops watching.
 */
export function installSessionEnd(router: Router, leave: Leave = BROWSER): () => void {
  return onSessionEnd((reason) => {
    clearCache();
    if (reason === "logout") closeDrafts();
    const route = router.currentRoute.value;
    if (reason === "swap") leave.to(AFTER_SWAP);
    else if (route.meta.requiresAuth) leave.to(loginUrl(route.fullPath));
    else if (reason === "logout") leave.reload();
    else flashNow({ category: "warning", message: SESSION_LOST });
  });
}
