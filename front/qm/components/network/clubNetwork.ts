/**
 * The club's relationship graph (`/stats/reseau/`), the parts that draw
 * nothing: the members and links drawn, a member's ties in words, the search,
 * which names to write on the graph and the rows of the table that says the
 * same as the graph.
 *
 * `GET /stats/network/` sends members by name and links as
 * `[a, b, a_ran, b_ran, mates, campaign]`, `a` and `b` indexes of `members`.
 */

import type { Schemas } from "@shared/api/client";
import { fold } from "@shared/search/query";

export type ClubNetwork = Schemas["ClubNetwork"];
export type Member = ClubNetwork["members"][number];

export interface ViewLink {
  /** Indexes of `members`. */
  a: number;
  b: number;
  games: number;
  /** One of them ran a game the other played in (else table-mates only). */
  gm: boolean;
}

/** What the graph draws: the members (indexes of `members`) and every link. */
export interface View {
  nodes: number[];
  links: ViewLink[];
}

/** A tie of one member, from their side. */
export interface Tie {
  other: number;
  /** Games this member ran with the other as a player. */
  ran: number;
  /** Games the other ran with this member as a player. */
  ranBy: number;
  mates: number;
  games: number;
  campaign: boolean;
}

type Row = ClubNetwork["links"][number];

const gamesOf = (row: Row) => row[2]! + row[3]! + row[4]!;

/**
 * Every link, and the members they join (the API sends only those, but a
 * member with no link would float alone).
 *
 * @param network - The graph as the API sends it.
 * @returns The members (by name, as sent) and links.
 */
export function buildView(network: ClubNetwork): View {
  const links: ViewLink[] = [];
  const linked = new Set<number>();
  for (const row of network.links) {
    const [a, b, aRan, bRan] = row as [number, number, number, number];
    links.push({ a, b, games: gamesOf(row), gm: aRan + bRan > 0 });
    linked.add(a).add(b);
  }
  const nodes = network.members.map((_, index) => index).filter((index) => linked.has(index));
  return { nodes, links };
}

/**
 * A member's ties, the strongest first (then by name).
 *
 * @param network - The graph.
 * @param index - The member (an index of `members`).
 * @returns One tie per member they shared a game with.
 */
export function tiesOf(network: ClubNetwork, index: number): Tie[] {
  const ties: Tie[] = [];
  for (const row of network.links) {
    const [a, b, aRan, bRan, mates, campaign] = row as [number, number, number, number, number, number];
    if (a !== index && b !== index) continue;
    const mine = a === index;
    ties.push({
      other: mine ? b : a,
      ran: mine ? aRan : bRan,
      ranBy: mine ? bRan : aRan,
      mates,
      games: aRan + bRan + mates,
      campaign: campaign === 1,
    });
  }
  const name = (tie: Tie) => network.members[tie.other]!.name;
  return ties.sort((x, y) => y.games - x.games || name(x).localeCompare(name(y), "fr"));
}

/**
 * The members whose name matches a search: those it starts, then those
 * containing it, by name; accents, case and apostrophes ignored.
 *
 * @param members - The members, by name.
 * @param query - What was typed.
 * @param limit - At most that many.
 * @returns Indexes of `members`.
 */
export function searchMembers(members: readonly Member[], query: string, limit: number): number[] {
  const wanted = fold(query.trim());
  if (!wanted) return [];
  const starts: number[] = [];
  const contains: number[] = [];
  members.forEach((member, index) => {
    const name = fold(member.name);
    if (name.startsWith(wanted)) starts.push(index);
    else if (name.includes(wanted)) contains.push(index);
  });
  return [...starts, ...contains].slice(0, limit);
}

/** The closest zoom on the graph (1: the whole graph). */
export const MAX_ZOOM = 12;

/** A member's disc on the graph (px at zoom 1): bigger with the games they took part in. */
export function radius(gamesPlayed: number): number {
  return Math.min(2.5 + Math.sqrt(gamesPlayed) * 0.9, 12);
}

/** Names always written, the busiest members first (the others as room allows). */
const ALWAYS_NAMED = 12;
/** Around a focused member, the names of their strongest ties only (a hub has hundreds). */
const FOCUS_NAMED = 30;

/**
 * The busiest members, whose names are always written.
 *
 * @param view - What is drawn.
 * @param members - The members.
 * @returns Indexes of `members`.
 */
export function busiestMembers(view: View, members: readonly Member[]): Set<number> {
  const busiest = [...view.nodes].sort((x, y) => members[y]!.games - members[x]!.games);
  return new Set(busiest.slice(0, ALWAYS_NAMED));
}

/**
 * What a focused member brings forward: themselves and everyone they share a
 * link with, those links, and the names written (theirs and their 30
 * strongest ties').
 *
 * @param view - What is drawn.
 * @param focus - The selected or hovered member.
 * @returns Indexes of `members` (`members`, `named`) and of `view.links` (`links`).
 */
export function focusOf(view: View, focus: number): { members: Set<number>; links: number[]; named: Set<number> } {
  const links: number[] = [];
  view.links.forEach((link, index) => {
    if (link.a === focus || link.b === focus) links.push(index);
  });
  const other = (index: number) => (view.links[index]!.a === focus ? view.links[index]!.b : view.links[index]!.a);
  const strongest = [...links].sort((x, y) => view.links[y]!.games - view.links[x]!.games).slice(0, FOCUS_NAMED);
  return {
    members: new Set([focus, ...links.map(other)]),
    links,
    named: new Set([focus, ...strongest.map(other)]),
  };
}

export interface TableRow {
  index: number;
  member: Member;
  ties: number;
  /** The strongest ties, at most three. */
  closest: { member: Member; games: number }[];
}

export type SortKey = "name" | "games" | "ties";

export interface TableSort {
  key: SortKey;
  descending: boolean;
}

/** The most connected members first: the most telling to read. */
export const DEFAULT_SORT: TableSort = { key: "ties", descending: true };

/**
 * The sort after a click on a column's header: the same column turns round,
 * another starts with names A→Z and numbers biggest first.
 *
 * @param current - The sort now.
 * @param key - The column clicked.
 * @returns The new sort.
 */
export function nextSort(current: TableSort, key: SortKey): TableSort {
  if (current.key === key) return { key, descending: !current.descending };
  return { key, descending: key !== "name" };
}

/**
 * The table's rows in a sort's order; equal rows by name.
 *
 * @param rows - The rows.
 * @param sort - The column and direction.
 * @returns A sorted copy.
 */
export function sortRows(rows: readonly TableRow[], sort: TableSort): TableRow[] {
  const byName = (x: TableRow, y: TableRow) => x.member.name.localeCompare(y.member.name, "fr");
  const value = (row: TableRow) => (sort.key === "games" ? row.member.games : row.ties);
  const direction = sort.descending ? -1 : 1;
  return [...rows].sort((x, y) =>
    sort.key === "name" ? direction * byName(x, y) : direction * (value(x) - value(y)) || byName(x, y),
  );
}

/**
 * The table under the graph, by name: every member, how many people they
 * played with and with whom the most.
 *
 * @param network - The graph.
 * @returns One row per member.
 */
export function tableRows(network: ClubNetwork): TableRow[] {
  const byMember = network.members.map(() => [] as { other: number; games: number }[]);
  for (const row of network.links) {
    const [a, b] = row as [number, number];
    const shared = gamesOf(row);
    byMember[a]!.push({ other: b, games: shared });
    byMember[b]!.push({ other: a, games: shared });
  }
  return network.members.map((member, index) => {
    const ties = byMember[index]!;
    const closest = [...ties]
      .sort((x, y) => y.games - x.games || network.members[x.other]!.name.localeCompare(network.members[y.other]!.name, "fr"))
      .slice(0, 3)
      .map((tie) => ({ member: network.members[tie.other]!, games: tie.games }));
    return { index, member, ties: ties.length, closest };
  });
}
