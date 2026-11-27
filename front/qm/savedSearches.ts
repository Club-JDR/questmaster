/**
 * The member's saved searches of the game list (`/users/me/saved-searches/`),
 * shared by the list's search bar and the header's search: loaded once per
 * member, forgotten when the session ends. A search is the list's URL query
 * string; opening it is following `/annonces/?<query>`.
 */

import { reactive, watch } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import { useSession } from "@shared/composables/useSession";

export type SavedSearch = Schemas["SavedSearch"];

const state = reactive<{ items: SavedSearch[]; userId: string | null }>({ items: [], userId: null });

async function load(userId: string): Promise<void> {
  state.userId = userId;
  try {
    const items = await apiGet("/users/me/saved-searches/");
    if (state.userId === userId) state.items = items;
  } catch {
    // Without them, the bar only lacks its shortcuts.
    if (state.userId === userId) state.items = [];
  }
}

/**
 * The member's saved searches (none for an anonymous visitor).
 *
 * @returns The reactive list (`items`).
 */
export function useSavedSearches(): { readonly items: SavedSearch[] } {
  const { session } = useSession();
  watch(
    () => session.user?.id ?? null,
    (userId) => {
      if (userId === null) {
        state.userId = null;
        state.items = [];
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
}

/** The list's address for a saved search. */
export function searchHref(query: string): string {
  return query ? `/annonces/?${query}` : "/annonces/";
}

/** Test helper: forget the loaded searches. */
export function resetSavedSearches(): void {
  state.items = [];
  state.userId = null;
}
