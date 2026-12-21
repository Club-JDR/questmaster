/**
 * Shared values of the CSS-only charts.
 * Club JDR tokens (assets/brand/tokens.json): blue = campagne/MJ, green = one
 * shot/joueur·euse, then the age-rating palette.
 */

export const C_BLUE = "var(--cj-campaign)";
export const C_GREEN = "var(--cj-oneshot)";
export const C_YELLOW = "var(--cj-plus16)";
export const C_RED = "var(--cj-plus18)";

export const RESTRICTION_COLORS: Record<string, string> = {
  all: C_GREEN,
  "16+": C_YELLOW,
  "18+": C_RED,
};

/** How the activity buckets read ("Activité par mois"). */
export const RYTHME_CAPTIONS: Record<string, string> = {
  day: "par jour",
  month: "par mois",
  year: "par année",
};

/** Basis of the ratios and activity bars: per game ("parties") or per session. */
export type Basis = "parties" | "sessions";

/** The bases offered by the statistics' view switch. */
export const BASES: { key: Basis; label: string }[] = [
  { key: "parties", label: "Par annonce" },
  { key: "sessions", label: "Par session" },
];

/**
 * A `conic-gradient` of consecutive slices.
 *
 * @param slices - Colour and share (any unit: they are normalised to the total).
 * @returns The CSS `background` value, or null when every share is zero.
 */
export function conicGradient(slices: { color: string; value: number }[]): string | null {
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  if (total === 0) return null;
  let start = 0;
  const stops = slices.map(({ color, value }) => {
    const end = start + (value / total) * 100;
    const stop = `${color} ${start.toFixed(2)}% ${end.toFixed(2)}%`;
    start = end;
    return stop;
  });
  return `conic-gradient(${stops.join(", ")})`;
}
