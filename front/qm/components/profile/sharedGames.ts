/** The games behind a count of the profile's network ("Entourage"), as its detail lists them. */

import type { Schemas } from "@shared/api/client";
import { formatDate } from "@shared/format";

type Network = Schemas["DashboardStats"]["network"];
type Person = Network["gms"][number];
type SharedGame = Network["games"][number];

/** Which list the person is in: the GMs the owner played with, or the players met. */
export type NetworkList = "gms" | "players";

/** One game of the detail: its link, type, date and who held which role. */
export interface SharedGameRow {
  slug: string;
  name: string;
  type: string;
  typeClass: string;
  date: string;
  role: string;
}

const TYPES: Record<SharedGame["type"], { label: string; classes: string }> = {
  campaign: { label: "Campagne", classes: "color-campaign" },
  oneshot: { label: "One-shot", classes: "color-oneshot" },
};

/**
 * Who held which role in a game shared with a person, as said on the owner's profile.
 *
 * @param list - The list the person is in.
 * @param game - The game.
 * @param person - The other member.
 * @param owner - The profile's owner, and whether the viewer is that owner ("vous").
 * @returns E.g. « MJ : Corentin · vous à sa table », « Même table · MJ : Corentin ».
 */
export function sharedRole(
  list: NetworkList,
  game: SharedGame,
  person: Person,
  owner: { id: string; name: string; own: boolean },
): string {
  const who = owner.own ? "vous" : owner.name;
  if (list === "gms") return `MJ : ${person.name} · ${who} à sa table`;
  if (game.gm?.id === owner.id) return `MJ : ${who} · ${person.name} à la table`;
  return game.gm ? `Même table · MJ : ${game.gm.name}` : "Même table";
}

/**
 * The games behind a person's count, latest first, as the detail lists them.
 *
 * @param list - The list the person is in.
 * @param person - The other member, with the slugs of the games shared.
 * @param games - The network's games, by slug.
 * @param owner - The profile's owner, and whether the viewer is that owner.
 * @returns One row per game the network describes.
 */
export function sharedGames(
  list: NetworkList,
  person: Person,
  games: ReadonlyMap<string, SharedGame>,
  owner: { id: string; name: string; own: boolean },
): SharedGameRow[] {
  return person.games.flatMap((slug) => {
    const game = games.get(slug);
    if (!game) return [];
    return [
      {
        slug,
        name: game.name,
        type: TYPES[game.type].label,
        typeClass: TYPES[game.type].classes,
        date: formatDate(game.date, "numeric"),
        role: sharedRole(list, game, person, owner),
      },
    ];
  });
}
