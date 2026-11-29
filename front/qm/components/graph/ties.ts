/** A tie between two members in words, the same on the profile's graph and the club's. */

export interface TieCounts {
  /** Games the other member ran with the owner as a player. */
  ranBy: number;
  /** Games the owner ran with the other member as a player. */
  ran: number;
  /** Games both played in. */
  mates: number;
}

const games = (n: number) => `${n} annonce${n > 1 ? "s" : ""}`;

/**
 * The tie, one line per kind, as said of the other member.
 *
 * @param tie - The counts, from the owner's side.
 * @param owner - The owner's name, or null for the viewer themself ("vous").
 * @returns The lines, for a tooltip or a list.
 */
export function tieLines(tie: TieCounts, owner: string | null): string[] {
  const line = (words: string, n: number) => `${words} (${games(n)})`;
  const lines: string[] = [];
  if (tie.ranBy) lines.push(line(owner ? `MJ de ${owner}` : "Votre MJ", tie.ranBy));
  if (tie.ran) lines.push(line(owner ? `A joué à la table de ${owner}` : "A été votre joueur·euse", tie.ran));
  if (tie.mates) lines.push(line(owner ? `A joué avec ${owner}` : "A joué avec vous", tie.mates));
  return lines;
}
