/**
 * The guided tours this browser has started, for the list of tours (`/aide/visites/`)
 * to mark them « Faite ». Kept on the device: a tour is never imposed, and nothing
 * depends on it but that mark.
 */

const STORAGE_KEY = "qm_tours_done";

/**
 * A tour's key: its page, with the profile's section (`?onglet=`) whose tour it is.
 *
 * @param path - The page's path.
 * @param section - Its `onglet`, if any.
 * @returns The key, as the list of tours writes its links.
 */
export function tourKey(path: string, section?: string | null): string {
  return section ? `${path}?onglet=${section}` : path;
}

/** The keys of the tours started here. */
export function toursDone(): Set<string> {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    return new Set(Array.isArray(stored) ? stored.filter((key): key is string => typeof key === "string") : []);
  } catch {
    return new Set(); // storage blocked or garbled
  }
}

/**
 * Record that a tour was started.
 *
 * @param key - Its `tourKey`.
 */
export function markTourDone(key: string): void {
  const done = toursDone();
  if (done.has(key)) return;
  done.add(key);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...done]));
  } catch {
    // Storage blocked: the mark is not kept.
  }
}
