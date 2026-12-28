/**
 * The Discord server's channels and roles by name (`/discord/directory/`), for the
 * pickers that save a Discord id: the scheduler's copy, never Discord itself. « Relire »
 * asks for a new reading, which the scheduler makes within a minute.
 */
import { ref } from "vue";

import { apiGet, apiSend, type Schemas } from "@shared/api/client";
import { useResource } from "@shared/composables/useResource";

export type DiscordDirectory = Schemas["DiscordDirectory"];
/** What a Discord id names: a text channel, a forum, a role. */
export type PickKind = "text" | "forum" | "role";

export interface PickOption {
  id: string;
  /** As Discord shows it: `#salon`, `@rôle`, a forum's name. */
  name: string;
  /** The channel's category, to group the options. */
  group: string | null;
}

const POLL_MS = 5_000;
const POLL_TRIES = 24; // two minutes: the scheduler reads it within one

/**
 * The options of a picker of one kind, in Discord's order.
 *
 * @param directory - The copy, or null while it loads.
 * @param kind - What the id names.
 * @returns The options (empty while nothing was read).
 */
export function optionsOf(directory: DiscordDirectory | null, kind: PickKind): PickOption[] {
  if (!directory) return [];
  if (kind === "role") return directory.roles.map((role) => ({ id: role.id, name: `@${role.name}`, group: null }));
  return directory.channels
    .filter((channel) => channel.kind === kind)
    .map((channel) => ({ id: channel.id, name: kind === "text" ? `#${channel.name}` : channel.name, group: channel.category }));
}

/**
 * What an id names on the server, as Discord shows it.
 *
 * @param directory - The copy, or null.
 * @param id - A Discord id, or nothing.
 * @returns `#salon`, `@rôle` or a forum's or category's name; null when unknown.
 */
export function nameOf(directory: DiscordDirectory | null, id: string | null | undefined): string | null {
  if (!directory || !id) return null;
  const channel = directory.channels.find((item) => item.id === id);
  if (channel) return channel.kind === "text" ? `#${channel.name}` : channel.name;
  const role = directory.roles.find((item) => item.id === id);
  return role ? `@${role.name}` : null;
}

/**
 * Channels by category, the categories in the order of their first channel.
 *
 * @param channels - Channels in Discord's order, each with its category's name.
 * @returns `[category, channels]` pairs, `""` for those outside any category.
 */
export function byCategory<T extends { category: string | null }>(channels: T[]): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const channel of channels) {
    const category = channel.category ?? "";
    groups.set(category, [...(groups.get(category) ?? []), channel]);
  }
  return [...groups];
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** The copy for a page, and « Relire », which waits for the scheduler's new reading. */
export function useDiscordDirectory() {
  const directory = useResource(() => apiGet("/discord/directory/"));
  const asking = ref(false);
  const failed = ref(false);

  async function reread(): Promise<void> {
    asking.value = true;
    failed.value = false;
    try {
      await apiSend("post", "/discord/directory/refresh/", {});
      await directory.refresh();
      for (let tries = 0; tries < POLL_TRIES && directory.data.value?.refreshing; tries++) {
        await wait(POLL_MS);
        await directory.refresh();
      }
      failed.value = Boolean(directory.data.value?.refreshing);
    } catch {
      failed.value = true;
    } finally {
      asking.value = false;
    }
  }

  return { directory, asking, failed, reread };
}
