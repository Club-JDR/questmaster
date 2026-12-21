/**
 * The rules' sanctions tables, as QuestMaster and the public site show them under each article.
 */

/**
 * The how-manieth time, in French.
 *
 * @param occurrence - From 1.
 * @returns « 1re fois », « 2e fois ».
 */
export function timeName(occurrence: number): string {
  return `${occurrence}${occurrence === 1 ? "re" : "e"} fois`;
}
