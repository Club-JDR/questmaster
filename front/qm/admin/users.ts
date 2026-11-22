/**
 * A member's "no longer a player" date (`not_player_as_of`): a naive UTC
 * column, serialised without an offset, shown and typed in Europe/Paris.
 */

import { fromNaiveUtc, fromParisInput, toParisInput } from "@shared/format";

/**
 * The date shown in the users list (the Jinja `%Y-%m-%d`), in Paris time.
 *
 * @param stored - `not_player_as_of` as the API sends it.
 * @returns E.g. "2026-11-22".
 */
export function formatInactiveSince(stored: string): string {
  return toParisInput(fromNaiveUtc(stored)).slice(0, 10);
}

/**
 * The value of the edit form's `datetime-local` input.
 *
 * @param stored - `not_player_as_of` as the API sends it, or null.
 * @returns The Paris wall-clock time, or "" when the member is active.
 */
export function inactiveSinceInput(stored: string | null): string {
  return stored ? toParisInput(fromNaiveUtc(stored)) : "";
}

/**
 * The value sent back to the API.
 *
 * @param input - The `datetime-local` input's value.
 * @returns The instant (stored as naive UTC by the API), or null when blank.
 */
export function inactiveSinceValue(input: string): string | null {
  return input ? fromParisInput(input) : null;
}
