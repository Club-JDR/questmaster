/**
 * Admin lists: the search and the page live in the query string (`?q=`,
 * `?page=`), so a list can be linked to and survives a reload.
 */

import { computed, ref, type ComputedRef, type Ref } from "vue";
import { useRoute, useRouter, type LocationQueryRaw } from "vue-router";

import { ApiError } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";

/** Rows per page (`ADMIN_PAGE_SIZE` in config/constants.py). */
export const ADMIN_PAGE_SIZE = 25;

export interface Page<T> {
  items: T[];
  page: number;
  pages: number;
  total: number;
}

/**
 * One page of a list loaded whole (the reference data: a few dozen rows).
 *
 * @param items - The (filtered) rows.
 * @param page - Wanted page, 1-based; clamped to the last page.
 * @param size - Rows per page.
 * @returns The page's rows and the pager's numbers.
 */
export function paginate<T>(items: T[], page: number, size = ADMIN_PAGE_SIZE): Page<T> {
  const pages = Math.max(1, Math.ceil(items.length / size));
  const current = Math.min(Math.max(1, page), pages);
  return {
    items: items.slice((current - 1) * size, current * size),
    page: current,
    pages,
    total: items.length,
  };
}

/**
 * The page numbers a pager shows, `null` for a gap (Flask-SQLAlchemy's
 * `iter_pages` defaults: the first 2, 2 before and 4 after the current, the last 2).
 *
 * @param page - Current page.
 * @param pages - Number of pages.
 * @returns Page numbers and gaps, in order.
 */
export function pageWindow(page: number, pages: number): (number | null)[] {
  const shown: (number | null)[] = [];
  let previous = 0;
  for (let number = 1; number <= pages; number++) {
    const edge = number <= 2 || number > pages - 2;
    const near = number >= page - 2 && number <= page + 4;
    if (!edge && !near) continue;
    if (number !== previous + 1) shown.push(null);
    shown.push(number);
    previous = number;
  }
  return shown;
}

/**
 * Whether a row matches the admin search: its id exactly, or a name containing
 * the text (case and accents ignored).
 *
 * @param search - The searched text.
 * @param id - The row's id.
 * @param names - The row's searchable texts.
 * @returns Whether the row is kept.
 */
export function matchesSearch(search: string, id: number | string, ...names: (string | null)[]): boolean {
  const wanted = fold(search.trim());
  if (!wanted) return true;
  if (String(id) === wanted) return true;
  return names.some((name) => name !== null && fold(name).includes(wanted));
}

function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

/** The list's `?q=` and `?page=`, and the links that change them. */
export interface ListQuery {
  search: ComputedRef<string>;
  page: ComputedRef<number>;
  /** Search for a text, back to the first page (an empty text resets). */
  setSearch: (text: string) => Promise<unknown>;
  /** The link to a page of the current search and filters. */
  pageLink: (page: number) => { query: LocationQueryRaw };
}

/** Read and write the list's query string. */
export function useListQuery(): ListQuery {
  const route = useRoute();
  const router = useRouter();
  const search = computed(() => (typeof route.query.q === "string" ? route.query.q : ""));
  const page = computed(() => {
    const number = Number(route.query.page);
    return Number.isInteger(number) && number > 0 ? number : 1;
  });
  return {
    search,
    page,
    setSearch: (text) => router.push({ query: text.trim() ? { q: text.trim() } : {} }),
    // Every filter of the list stays (`?q=`, and e.g. the logs' `?level=`).
    pageLink: (number) => ({ query: { ...route.query, page: number } }),
  };
}

/**
 * Whether the visitor is on a list: pointing at it with a mouse, or in it with the
 * keyboard. Rows must not move then (a click would land on another one).
 *
 * @param list - The list's element.
 * @returns False when there is no list.
 */
export function isInUse(list: HTMLElement | null): boolean {
  if (!list) return false;
  const mouse = window.matchMedia?.("(hover: hover)").matches ?? false; // a tap leaves :hover behind
  return (mouse && list.matches(":hover")) || list.querySelector(":focus-visible") !== null;
}

/** What an admin action did, shown above the list. */
export interface ActionStatus {
  ok: boolean;
  message: string;
}

/** A list's delete action: one at a time, its outcome, then the list reloaded. */
export interface Deletion<T> {
  busy: Ref<boolean>;
  status: Ref<ActionStatus | null>;
  run: (row: T) => Promise<void>;
}

/**
 * Delete a row of a list, then reload it.
 *
 * @param remove - Deletes the row through the API.
 * @param reload - Reloads the list (its `refresh`: the rows stay while it runs).
 * @param messages - `done` once deleted, `inUse` when the API refuses with
 *     `RESOURCE_IN_USE`, `byCode` for other refusals this list words, `failed` otherwise.
 * @returns The busy flag, the outcome and the action.
 */
export function useDeletion<T>(
  remove: (row: T) => Promise<unknown>,
  reload: () => Promise<unknown>,
  messages: { done: string; inUse?: string; byCode?: Record<string, string>; failed?: string },
): Deletion<T> {
  const { busy, run: runAction } = useAction();
  const status = ref<ActionStatus | null>(null);
  async function run(row: T): Promise<void> {
    await runAction(
      async () => {
        status.value = null;
        await remove(row);
        status.value = { ok: true, message: messages.done };
        await reload();
      },
      (error) => {
        const failed = messages.failed ?? "La suppression a échoué.";
        const worded = error instanceof ApiError ? messages.byCode?.[error.code] : undefined;
        status.value = { ok: false, message: worded ?? adminError(error, {}, failed, messages.inUse) };
      },
    );
  }
  return { busy, status, run };
}

/**
 * The French message for a failed admin write: the field's wording for a
 * `VALIDATION_ERROR` naming a field (`details.field` or `details.fields`), the conflict's for a
 * `RESOURCE_IN_USE`, the fallback otherwise.
 *
 * @param error - What the API call threw.
 * @param byField - Wordings by the field the service refused.
 * @param fallback - The message when nothing more specific applies.
 * @param inUse - The message when the row is still used elsewhere.
 * @returns The message to show.
 */
export function adminError(
  error: unknown,
  byField: Record<string, string>,
  fallback: string,
  inUse?: string,
): string {
  if (!(error instanceof ApiError)) return fallback;
  if (error.code === "RESOURCE_IN_USE" && inUse) return inUse;
  if (error.code === "PERMISSION_REQUIRED" || error.code === "ADMIN_REQUIRED")
    return "Vous n'avez pas la permission de faire cette action.";
  if (error.code !== "VALIDATION_ERROR") return fallback;
  // A service names one field (`details.field`), the body's schema each refused one (`details.fields`).
  const { field, fields } = error.details;
  const named = [
    ...(typeof field === "string" ? [field] : []),
    ...(fields && typeof fields === "object" ? Object.keys(fields) : []),
  ];
  const known = named.find((name) => byField[name]);
  return known ? byField[known]! : fallback;
}
