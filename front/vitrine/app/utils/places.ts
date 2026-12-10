/**
 * What a game's seats say: "Inscriptions closes", "Complet", or the seats left.
 *
 * @param partySize - The game's seats.
 * @param playerCount - The players registered.
 * @param closed - Registration closed by the GM.
 * @returns The French label.
 */
export function placesLabel(partySize: number, playerCount: number, closed = false): string {
  if (closed) return "Inscriptions closes";
  const left = partySize - playerCount;
  if (left <= 0) return "Complet";
  return `${left} place${left > 1 ? "s" : ""} sur ${partySize}`;
}
