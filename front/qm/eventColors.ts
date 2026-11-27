/**
 * A special event's colour (set freely by an admin, an RGB integer) as a
 * background, with the text that reads best on it: Nuit or Ivoire, the higher
 * contrast of the two (WCAG 2.2 AA asks 4.5:1; any colour reaches at least ~4.7
 * with one of them). An event without a colour takes Or.
 */

// Relative luminances of --cj-nuit and --cj-ivoire (assets/brand/tokens.json).
const NUIT_LUMINANCE = 0.00594;
const IVOIRE_LUMINANCE = 0.891;

function channel(value: number): number {
  const c = value / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

/** The WCAG relative luminance of an RGB integer (`0xff7a00`). */
export function luminance(color: number): number {
  const [r, g, b] = [(color >> 16) & 0xff, (color >> 8) & 0xff, color & 0xff].map(channel);
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

// A type, not an interface: it then fits Vue's `style` binding.
export type EventColors = { background: string; color: string };

/**
 * The inline style of something in an event's colour.
 *
 * @param color - The event's colour, or null.
 * @returns `background` and the text `color` (CSS values).
 */
export function eventColors(color: number | null | undefined): EventColors {
  if (color === null || color === undefined) return { background: "var(--cj-or)", color: "var(--cj-nuit)" };
  const light = luminance(color);
  const onNuit = (light + 0.05) / (NUIT_LUMINANCE + 0.05);
  const onIvoire = (IVOIRE_LUMINANCE + 0.05) / (light + 0.05);
  return {
    background: `#${color.toString(16).padStart(6, "0")}`,
    color: onNuit >= onIvoire ? "var(--cj-nuit)" : "var(--cj-ivoire)",
  };
}
