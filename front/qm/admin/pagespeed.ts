/**
 * A Lighthouse audit of a published page, by Google's PageSpeed Insights API
 * (free; called from the browser, with the deployment's key when it has one:
 * `/config.json` `pagespeedKey`, otherwise Google's small keyless quota).
 */

const API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed";
export const CATEGORIES = ["performance", "accessibility", "best-practices", "seo"] as const;
export type Category = (typeof CATEGORIES)[number];

export const CATEGORY_LABELS: Record<Category, string> = {
  performance: "Performance",
  accessibility: "Accessibilité",
  "best-practices": "Bonnes pratiques",
  seo: "SEO",
};

export type Strategy = "mobile" | "desktop";

/** The scores of an audit (0–100; null when Lighthouse could not score a category). */
export type Scores = Record<Category, number | null>;

/**
 * The API call auditing a page.
 *
 * @param pageUrl - The page's public URL.
 * @param strategy - The device Lighthouse emulates.
 * @param key - The deployment's API key, if any.
 * @returns The request URL.
 */
export function auditUrl(pageUrl: string, strategy: Strategy, key = ""): string {
  const query = new URLSearchParams({ url: pageUrl, strategy, locale: "fr" });
  for (const category of CATEGORIES) query.append("category", category.toUpperCase().replace("-", "_"));
  if (key) query.set("key", key);
  return `${API}?${query}`;
}

/** The full report on PageSpeed Insights' own page. */
export function reportUrl(pageUrl: string, strategy: Strategy): string {
  return `https://pagespeed.web.dev/analysis?${new URLSearchParams({ url: pageUrl, form_factor: strategy })}`;
}

interface Answer {
  lighthouseResult?: { categories?: Partial<Record<Category, { score: number | null }>> };
}

/**
 * The scores of an API answer, as percentages.
 *
 * @param answer - The `runPagespeed` JSON.
 * @returns A score per category.
 */
export function readScores(answer: Answer): Scores {
  const categories = answer.lighthouseResult?.categories ?? {};
  return Object.fromEntries(
    CATEGORIES.map((category) => {
      const score = categories[category]?.score;
      return [category, typeof score === "number" ? Math.round(score * 100) : null];
    }),
  ) as Scores;
}

/** What went wrong, worded for the editor: Google's quota, the page, the network. */
export function auditError(status: number | null): string {
  if (status === 429)
    return "Google limite le nombre d'audits sans clé : réessayez dans quelques minutes, ou ouvrez le rapport complet.";
  if (status !== null && status >= 400 && status < 500)
    return "Google n'a pas pu auditer cette page : vérifiez qu'elle est bien en ligne.";
  return "L'audit n'a pas abouti (réseau ou service de Google indisponible).";
}

/**
 * Audit a published page.
 *
 * @param pageUrl - The page's public URL.
 * @param strategy - The device Lighthouse emulates.
 * @param key - The deployment's API key, if any.
 * @param signal - Aborts the audit (the page is left).
 * @returns The scores.
 * @throws AuditError - With the HTTP status, null for a network failure.
 */
export async function runAudit(pageUrl: string, strategy: Strategy, key: string, signal?: AbortSignal): Promise<Scores> {
  let response: Response;
  try {
    response = await fetch(auditUrl(pageUrl, strategy, key), { credentials: "omit", signal });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new AuditError(null);
  }
  if (!response.ok) throw new AuditError(response.status);
  return readScores((await response.json()) as Answer);
}

export class AuditError extends Error {
  constructor(readonly status: number | null) {
    super(`PageSpeed audit failed (${status ?? "network"})`);
  }
}
