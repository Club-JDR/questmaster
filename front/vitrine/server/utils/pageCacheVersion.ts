/**
 * Keeps the page cache (`swr` in routeRules) in step with QuestMaster: the API
 * gives a version of the site's pages (`/public/cache-version/`), changed by a
 * content edit, a membership tier change or the admin cache panel. When it
 * changes, every cached page is dropped and rendered afresh on its next visit.
 */

interface PageCacheWatch {
  /** Read the API's current version. */
  fetchVersion: () => Promise<string>;
  /** Drop every cached page. */
  clear: () => Promise<void>;
  /** Least time between two reads of the version, in milliseconds. */
  intervalMs: number;
}

/**
 * Build the check run before answering a request: it reads the version at most
 * once per interval (concurrent requests share the read) and drops the pages
 * when the version moved. An unreachable API keeps the pages as they are.
 *
 * @param watch - How to read the version and drop the pages, and how often.
 * @returns The check, given the current time (milliseconds).
 */
export function watchPageCacheVersion({ fetchVersion, clear, intervalMs }: PageCacheWatch) {
  let known: string | undefined;
  let checkedAt = Number.NEGATIVE_INFINITY;
  let reading: Promise<void> | null = null;

  async function read(): Promise<void> {
    try {
      const version = await fetchVersion();
      if (known !== undefined && version !== known) await clear();
      known = version;
    } catch {
      // API or cache unreachable: keep serving the pages, try again next interval.
    } finally {
      reading = null;
    }
  }

  return (now: number): Promise<void> => {
    if (reading) return reading;
    if (now - checkedAt < intervalMs) return Promise.resolve();
    checkedAt = now;
    reading = read();
    return reading;
  };
}
