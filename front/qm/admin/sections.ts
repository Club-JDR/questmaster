/**
 * The admin sections: the admin shell's sidebar and dashboard, the header's
 * admin menu, and who may open each one (`sections.json`, checked by tests/test_admin_sections.py).
 */

import type { Schemas } from "@shared/api/client";

import { showsAdmin } from "../navigation";
import type { AdminAccess } from "./access";
import data from "./sections.json";

export interface AdminSection {
  label: string;
  icon: string;
  href: string;
  /** The capability that opens it to a delegated user; null = admins only. */
  permission: string | null;
  /** Extra path prefixes highlighting it (pages it links to, not in the menu). */
  activeOn?: string[];
  /** The counts of `/admin/waiting/` its badge adds up. */
  waiting?: string[];
  /** The slug of its article in the admins' guide, behind its pages' « Aide » button. */
  help: string;
}

export interface AdminGroup {
  label: string;
  icon: string;
  /** Also in the main bar's admin menu (the daily groups). */
  header?: boolean;
  sections: AdminSection[];
}

type User = Schemas["User"];

export const ADMIN_GROUPS: AdminGroup[] = data.groups;

/**
 * Whether a user may open an admin page (the API checks it again).
 *
 * @param user - The logged-in user, or null.
 * @param permission - The page's capability; null = admins only.
 * @returns True for an admin, or for a holder of the capability.
 */
export function canOpen(user: User | null, permission: string | null): boolean {
  if (!user) return false;
  if (user.is_admin) return true;
  return permission !== null && user.permissions.includes(permission);
}

/**
 * Whether a user may open an admin page, by its `meta.admin`.
 *
 * @param user - The logged-in user, or null.
 * @param access - The page's access rule.
 * @returns Whether the admin shell shows the page.
 */
export function mayOpenPage(user: User | null, access: AdminAccess): boolean {
  return access === "panel" ? showsAdmin(user) : canOpen(user, access.permission);
}

/**
 * The groups and sections a user may open; empty groups are dropped.
 *
 * @param user - The logged-in user, or null.
 * @returns The visible groups, in menu order.
 */
export function visibleGroups(user: User | null): AdminGroup[] {
  return ADMIN_GROUPS.map((group) => ({
    ...group,
    sections: group.sections.filter((section) => canOpen(user, section.permission)),
  })).filter((group) => group.sections.length > 0);
}

/**
 * The groups of the main bar's admin menu: the daily ones the user may open.
 * The rest is on the dashboard, in the sidebar and in the powerbar.
 *
 * @param user - The logged-in user, or null.
 * @returns The visible groups flagged `header`, in menu order.
 */
export function headerGroups(user: User | null): AdminGroup[] {
  return visibleGroups(user).filter((group) => group.header);
}

/**
 * The section a page belongs to: the longest section path (or `activeOn`
 * prefix) the page's path starts with, as `active_admin_href` in Python.
 *
 * @param path - The current path.
 * @returns The section's `href`, or null (the dashboard).
 */
export function activeSection(path: string): string | null {
  let best: string | null = null;
  let length = 0;
  for (const section of ADMIN_GROUPS.flatMap((group) => group.sections)) {
    for (const prefix of [section.href, ...(section.activeOn ?? [])]) {
      if (path.startsWith(prefix) && prefix.length > length) {
        best = section.href;
        length = prefix.length;
      }
    }
  }
  return best;
}

/**
 * The admins' guide article explaining a page: its section's, the dashboard's
 * for `/admin/`, none for a path of no section.
 *
 * @param path - The current path.
 * @returns The help centre's address of the article, or null.
 */
export function helpOf(path: string): string | null {
  const href = activeSection(path);
  let slug: string | undefined;
  if (href) slug = ADMIN_GROUPS.flatMap((group) => group.sections).find((section) => section.href === href)?.help;
  else if (path === "/admin/") slug = data.dashboardHelp;
  return slug ? `/aide/${slug}/` : null;
}

const WIDENS: Record<string, string> = data.widens;

/**
 * What a capability opens, for the permissions page: its sections, else what it widens.
 *
 * @param key - The capability's key.
 * @returns « Annonces, Modération »-like labels, or the `widens` text; empty for an unknown key.
 */
export function opensOf(key: string): string {
  const sections = ADMIN_GROUPS.flatMap((group) => group.sections).filter((section) => section.permission === key);
  return sections.length ? sections.map((section) => section.label).join(", ") : (WIDENS[key] ?? "");
}
