/**
 * What a game's seats say: "Inscriptions closes", "Complet", or the seats left.
 * A game picking its players (`selection`) is never full while open: its
 * registrations are applications, and may outnumber the seats.
 *
 * @param partySize - The game's seats.
 * @param playerCount - The players registered.
 * @param closed - Registration closed by the GM.
 * @param selection - The GM picks the players among the applicants.
 * @returns The French label.
 */
export function placesLabel(
  partySize: number,
  playerCount: number,
  closed = false,
  selection = false,
): string {
  if (closed) return "Inscriptions closes";
  const left = partySize - playerCount;
  if (left <= 0) {
    if (!selection) return "Complet";
    return `Sur sélection · ${playerCount} inscrit·e${playerCount > 1 ? "s" : ""} pour ${partySize} place${partySize > 1 ? "s" : ""}`;
  }
  const seats = `${left} place${left > 1 ? "s" : ""} sur ${partySize}`;
  return selection ? `${seats} · sur sélection` : seats;
}
