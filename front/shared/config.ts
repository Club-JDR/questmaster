/**
 * Runtime values Flask injects into the shell (`qm/views/front.py`): the few
 * things Jinja pages get from context processors. No user data.
 */

/** A message a Jinja route flashed before redirecting to a front page. */
export interface Flash {
  /** Flask's category: "success", "warning", "danger", anything else is info. */
  category: string;
  message: string;
}

export interface FrontConfig {
  version: string;
  siteUrl: string;
  flashes: Flash[];
}

const FALLBACK: FrontConfig = { version: "", siteUrl: "https://club-jdr.fr", flashes: [] };

let cached: FrontConfig | null = null;

/** The injected config, or safe defaults when absent (unit tests, `vite preview`). */
export function frontConfig(): FrontConfig {
  if (cached) return cached;
  const element = document.getElementById("qm-front-config");
  try {
    cached = { ...FALLBACK, ...(element ? JSON.parse(element.textContent ?? "{}") : {}) };
  } catch {
    cached = FALLBACK;
  }
  return cached as FrontConfig;
}
