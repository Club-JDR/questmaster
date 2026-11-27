/**
 * The club's design tokens as the build resolves them
 * (`assets/brand/tokens.json` → `assets/brand/build-tokens.mjs` →
 * `/brand/tokens.json`), shown by the "Charte graphique".
 */

export interface TokenColor {
  id: string;
  name: string;
  usage: string;
  css: string;
  hex: string;
  value: string;
}

export interface TokenFont {
  id: string;
  name: string;
  usage: string;
  css: string;
  value: string;
}

export interface ThemeColor {
  key: string;
  hex: string;
  value: string;
  ref: string | null;
}

export interface FrostPair {
  fg: string;
  surface: string;
  ratio: number;
  min: number;
  pass: boolean;
}

export interface ThemeTokens {
  id: string;
  name: string;
  colors: ThemeColor[];
  frost?: {
    card: number;
    veil: number;
    zebra: number;
    haze: number;
    worstBackdropHex: string;
    /** Clearer glass of the navigation surfaces (`glass-nav`). */
    glass?: number;
    pairs: FrostPair[];
  };
}

export interface ContrastPair {
  fgName: string;
  bgName: string;
  fgValue: string;
  bgValue: string;
  ratio: number;
  context: string;
  pass: boolean;
}

export interface DesignTokens {
  brand: TokenColor[];
  semantic: TokenColor[];
  font: TokenFont[];
  themes: ThemeTokens[];
  contrast: { required: ContrastPair[]; forbidden: ContrastPair[] };
}

/** Where the build puts the resolved tokens (a static file, not the API). */
export const TOKENS_URL = "/brand/tokens.json";

/** The glass surfaces of a theme's frost table, in column order. */
export const FROST_SURFACES = ["verre", "voile", "zébrage", "verre liquide"] as const;

/**
 * Load the resolved tokens.
 *
 * @returns The tokens, or null when the assets have not been built (or the file is unreadable).
 */
export async function loadDesignTokens(): Promise<DesignTokens | null> {
  try {
    const response = await fetch(TOKENS_URL, { credentials: "omit" });
    return response.ok ? ((await response.json()) as DesignTokens) : null;
  } catch {
    return null;
  }
}

/** A ratio as the charte writes it: "4.52:1". */
export function ratio(value: number): string {
  return `${value.toFixed(2)}:1`;
}

/** A frost opacity as a percentage ("85"), without trailing zeros. */
export function percent(value: number): string {
  return String(Number((value * 100).toFixed(4)));
}
