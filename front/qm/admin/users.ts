/**
 * A member's "no longer a player" date (`not_player_as_of`): a naive UTC
 * column, serialised without an offset, shown and typed in Europe/Paris.
 */

import { fromParisInput, toParisInput } from "@shared/format";

/**
 * The stored value as an instant (the API sends it without an offset: UTC).
 *
 * @param stored - `not_player_as_of` as the API sends it.
 * @returns An ISO 8601 instant.
 */
function asInstant(stored: string): string {
  return /(Z|[+-]\d{2}:\d{2})$/.test(stored) ? stored : `${stored}Z`;
}

/**
 * The date shown in the users list (the Jinja `%Y-%m-%d`), in Paris time.
 *
 * @param stored - `not_player_as_of` as the API sends it.
 * @returns E.g. "2026-11-22".
 */
export function formatInactiveSince(stored: string): string {
  return toParisInput(asInstant(stored)).slice(0, 10);
}

/**
 * The value of the edit form's `datetime-local` input.
 *
 * @param stored - `not_player_as_of` as the API sends it, or null.
 * @returns The Paris wall-clock time, or "" when the member is active.
 */
export function inactiveSinceInput(stored: string | null): string {
  return stored ? toParisInput(asInstant(stored)) : "";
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
