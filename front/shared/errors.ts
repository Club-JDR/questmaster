/** Failures told to the visitor in the page's own words, but worth a trace. */

import { ApiError } from "./api/client";

/**
 * Log what is not an answer of the API: a bug in the page, or the network.
 *
 * @param context - What failed.
 * @param error - What was thrown.
 */
export function logUnexpected(context: string, error: unknown): void {
  if (!(error instanceof ApiError)) console.error(context, error);
}
