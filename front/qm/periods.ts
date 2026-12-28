/**
 * The statistics periods (`STATS_PERIODS` in config/constants.py), chosen in
 * the query string (`?period=`) on `/stats/` and the dashboard.
 */

import type { LocationQuery } from "vue-router";

export type Period = "month" | "quarter" | "year" | "all";

export const PERIODS: { key: Period; label: string }[] = [
  { key: "month", label: "Mois" },
  { key: "quarter", label: "3 mois" },
  { key: "year", label: "Année" },
  { key: "all", label: "Depuis le début" },
];

/**
 * The period a query string asks for.
 *
 * @param query - The route's query.
 * @returns The requested period; the default (`all`) when absent or unknown.
 */
export function parsePeriod(query: LocationQuery): Period {
  const requested = query.period;
  return PERIODS.some((p) => p.key === requested) ? (requested as Period) : "all";
}
