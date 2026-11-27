/**
 * The member's saved searches of the game list (`/users/me/saved-searches/`),
 * shared by the list's search bar and the header's search: loaded once per
 * member, forgotten when the session ends. A search is the list's URL query
 * string; opening it is following `/annonces/?<query>`.
 *
 * Changing a search's filters happens on the list: « Mes préférences » marks it
 * as `editing` and opens it; the list's bar then offers to update it.
 */

import { reactive, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import { useSession } from "@shared/composables/useSession";

export type SavedSearch = Schemas["SavedSearch"];

const state = reactive<{
  items: SavedSearch[];
  userId: string | null;
  editing: string | null;
  /** The member's list has come back (or failed: then empty). */
  loaded: boolean;
}>({
  items: [],
  userId: null,
  editing: null,
  loaded: false,
});

async function load(userId: string): Promise<void> {
  state.userId = userId;
  state.loaded = false;
  try {
    const items = await apiGet("/users/me/saved-searches/");
    if (state.userId === userId) state.items = items;
  } catch {
    // Without them, the bar only lacks its shortcuts.
    if (state.userId === userId) state.items = [];
  }
  if (state.userId === userId) state.loaded = true;
}

/**
 * The member's saved searches (none for an anonymous visitor).
 *
 * @returns The reactive list (`items`).
 */
export function useSavedSearches(): {
  readonly items: SavedSearch[];
  readonly editing: string | null;
  readonly loaded: boolean;
} {
  const { session } = useSession();
  watch(
    () => session.user?.id ?? null,
    (userId) => {
      if (userId === null) {
        state.userId = null;
        state.items = [];
        state.editing = null;
      } else if (state.userId !== userId) {
        void load(userId);
      }
    },
    { immediate: true },
  );
  return state;
}

/**
 * Save the list's current search.
 *
 * @param name - What the member calls it.
 * @param query - The list's URL query string.
 * @returns The saved search.
 * @throws {ApiError} When refused (`SAVED_SEARCHES_FULL`, a bad name).
 */
export async function saveSearch(name: string, query: string): Promise<SavedSearch> {
  const saved = await apiSend("post", "/users/me/saved-searches/", {}, { name, query });
  state.items = [...state.items, saved];
  return saved;
}

/**
 * Delete a saved search.
 *
 * @param id - The saved search's id.
 * @throws {ApiError} When it is gone already (404).
 */
export async function deleteSearch(id: string): Promise<void> {
  await apiSend("delete", "/users/me/saved-searches/{searchId}/", { searchId: id });
  state.items = state.items.filter((search) => search.id !== id);
  if (state.editing === id) state.editing = null;
}

function replaced(saved: SavedSearch): void {
  state.items = state.items.map((item) => (item.id === saved.id ? saved : item));
}

/**
 * Rename a saved search, or change its filters.
 *
 * @param id - The saved search's id.
 * @param changes - The new `name` and/or `query`.
 * @returns The saved search, updated.
 * @throws {ApiError} When refused (a bad name, 404).
 */
export async function updateSearch(id: string, changes: { name?: string; query?: string }): Promise<SavedSearch> {
  const saved = await apiSend("patch", "/users/me/saved-searches/{searchId}/", { searchId: id }, changes);
  replaced(saved);
  return saved;
}

/**
 * Move a saved search one place up or down.
 *
 * @param id - The saved search's id.
 * @param step - -1 (up) or 1 (down).
 * @throws {ApiError} When refused (the list changed elsewhere).
 */
export async function moveSearch(id: string, step: -1 | 1): Promise<void> {
  const ids = state.items.map((item) => item.id);
  const from = ids.indexOf(id);
  const to = from + step;
  if (from < 0 || to < 0 || to >= ids.length) return;
  [ids[from], ids[to]] = [ids[to]!, ids[from]!];
  state.items = await apiSend("put", "/users/me/saved-searches/order/", {}, { ids });
}

/** Mark a saved search as the one whose filters the list's bar offers to update (null: none). */
export function editSearch(id: string | null): void {
  state.editing = id;
}

/** The list's address for a saved search. */
export function searchHref(query: string): string {
  return query ? `/annonces/?${query}` : "/annonces/";
}

/** Test helper: forget the loaded searches. */
export function resetSavedSearches(): void {
  state.items = [];
  state.userId = null;
  state.editing = null;
  state.loaded = false;
}
