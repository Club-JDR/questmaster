/** A list's page number, read from the address (`?page=`). */
import type { LocationQueryValue } from "vue-router";

/**
 * The page a `?page=` value asks for: a whole number from 1, else the first page.
 *
 * @param value - The query value (repeated: the first one counts).
 * @returns The page number.
 */
export function pageFrom(value: LocationQueryValue | LocationQueryValue[] | undefined): number {
  const raw = Array.isArray(value) ? value[0] : value;
  const page = Number(raw);
  return Number.isInteger(page) && page >= 1 ? page : 1;
}
