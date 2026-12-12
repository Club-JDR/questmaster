/**
 * Find names (systems, VTTs…) from what one types in a picker: words in any
 * order, initials (« adc », « D&D »), a typo or two, the best matches first.
 */
import { closest, fold } from "./query";

/** Words of a text, folded, without punctuation. */
function wordsOf(text: string): string[] {
  return fold(text)
    .split(/[^\p{L}\d]+/u)
    .filter(Boolean);
}

/**
 * How well a name matches typed text: lower is better, null when it does not.
 *
 * @param typed - What was typed.
 * @param label - The name to test.
 * @returns 0 the name starts with it, 1 a word does, 2 every typed word (two letters or more) is in it, 3 its initials, 4 close to a typo; null otherwise.
 */
export function matchRank(typed: string, label: string): number | null {
  const query = fold(typed.trim());
  const name = fold(label);
  const typedWords = wordsOf(typed);
  if (!query || typedWords.length === 0) return 0;
  if (name.startsWith(query)) return 0;
  const words = wordsOf(label);
  if (words.some((word) => word.startsWith(query))) return 1;
  if (typedWords.every((word) => word.length >= 2 && name.includes(word))) return 2;
  const initials = words.map((word) => word[0]).join("");
  if (typedWords.join("").length >= 2 && initials.startsWith(typedWords.join(""))) return 3;
  const typos = typedWords.every((word) => word.length >= 4 && closest(word, words) !== null);
  return typos ? 4 : null;
}

/**
 * The items whose name matches typed text, best first (then by their order).
 *
 * @param typed - What was typed.
 * @param items - The items to search.
 * @param labelOf - An item's name.
 * @returns The matching items.
 */
export function rankMatches<T>(typed: string, items: readonly T[], labelOf: (item: T) => string): T[] {
  return items
    .map((item, index) => ({ item, index, rank: matchRank(typed, labelOf(item)) }))
    .filter((entry): entry is { item: T; index: number; rank: number } => entry.rank !== null)
    .sort((a, b) => a.rank - b.rank || a.index - b.index)
    .map((entry) => entry.item);
}
