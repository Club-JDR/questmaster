/**
 * What waits for the user in the admin (`/admin/waiting/`): the dashboard's
 * « Ce qui m'attend » and the badges of the sidebar and the header's admin
 * menu. One copy for the whole app, loaded for those the admin menu shows to
 * and refreshed on each admin page; when it cannot be loaded, no badge shows.
 */

import { reactive, readonly } from "vue";

import { apiGet, type Schemas } from "@shared/api/client";

export type AdminWaiting = Schemas["AdminWaiting"];
export type WaitingKey = keyof AdminWaiting;

interface WaitingState {
  counts: AdminWaiting | null;
  status: "idle" | "loading" | "ready" | "failed";
}

const state = reactive<WaitingState>({ counts: null, status: "idle" });
let inFlight: Promise<void> | null = null;

/** The counts and whether they are in. */
export const waiting = readonly(state);

/**
 * Load the counts again; a call while one is under way shares it.
 *
 * @returns A promise settled once the counts are in (or given up on).
 */
export function refreshWaiting(): Promise<void> {
  if (state.status === "idle") state.status = "loading";
  inFlight ??= Promise.resolve()
    .then(() => apiGet("/admin/waiting/"))
    .then((counts) => {
      state.counts = counts;
      state.status = "ready";
    })
    .catch(() => {
      if (!state.counts) state.status = "failed";
    })
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

/** Forget the counts (another user, or logged out). */
export function clearWaiting(): void {
  state.counts = null;
  state.status = "idle";
}

/**
 * A section's badge: the sum of its counts, or null when there is nothing to show.
 *
 * @param keys - The section's counts (`waiting` in `sections.json`).
 * @param counts - The counts, or null while they are not in.
 * @returns A positive number, or null.
 */
export function badgeCount(keys: readonly string[] | undefined, counts: AdminWaiting | null): number | null {
  if (!keys?.length || !counts) return null;
  const total = keys.reduce((sum, key) => sum + (counts[key as WaitingKey] ?? 0), 0);
  return total > 0 ? total : null;
}

export interface WaitingItem {
  key: WaitingKey;
  label: string;
  icon: string;
  /** The list it counts. */
  to: string | { path: string; query: Record<string, string> };
  /** A figure to know, nothing to act on. */
  info?: boolean;
}

/** The dashboard's « Ce qui m'attend », in its order. */
export const WAITING_ITEMS: WaitingItem[] = [
  {
    key: "todos_mine",
    label: "Tâches à moi",
    icon: "ph-user-circle-check",
    to: { path: "/admin/todo/", query: { q: "état:à-moi" } },
  },
  {
    key: "todos_unassigned",
    label: "Tâches à prendre",
    icon: "ph-list-checks",
    to: { path: "/admin/todo/", query: { q: "état:à-prendre" } },
  },
  {
    key: "decisions_to_vote",
    label: "Décisions à voter",
    icon: "ph-gavel",
    to: "/admin/decisions/",
  },
  {
    key: "projects_to_answer",
    label: "Projets à valider",
    icon: "ph-kanban",
    to: { path: "/admin/projets/", query: { q: "état:à-valider" } },
  },
  {
    key: "letters_to_moderate",
    label: "Lettres de gratitude à modérer",
    icon: "ph-envelope-simple",
    to: "/admin/gratitude/",
  },
  {
    key: "discord_tasks_failed",
    label: "Envois Discord en échec",
    icon: "ph-queue",
    to: { path: "/admin/discord/tasks/", query: { status: "failed" } },
  },
  {
    key: "infractions_recent",
    label: "Infractions ces 7 derniers jours",
    icon: "ph-warning-octagon",
    to: "/admin/infractions/",
    info: true,
  },
];

/**
 * The items the user may see, with their count.
 *
 * @param items - The items, in order.
 * @param counts - The counts, or null while they are not in.
 * @returns The items whose count is not null.
 */
export function visibleWaiting(items: WaitingItem[], counts: AdminWaiting | null): (WaitingItem & { count: number })[] {
  if (!counts) return [];
  return items.flatMap((item) => {
    const count = counts[item.key];
    return count === null || count === undefined ? [] : [{ ...item, count }];
  });
}
