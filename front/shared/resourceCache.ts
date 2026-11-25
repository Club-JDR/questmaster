/**
 * What pages loaded lately, so that going back to one shows it at once while it
 * reloads. In memory only: a page load starts empty, and so does a login, a logout
 * or a view-as (full loads). Any write forgets everything (`api/client.ts`), as does
 * a session ending under an open page (`qm/sessionEnd.ts`): no list of what each
 * write changes to keep up to date.
 */

/** Younger than this, an entry is shown without being reloaded. */
export const FRESH_MS = 10_000;
/** Older than this, an entry is not shown. */
export const MAX_AGE_MS = 5 * 60_000;
export const MAX_ENTRIES = 50;

interface Entry {
  data: unknown;
  loadedAt: number;
  /** Rank of the request that brought it: a slower, earlier one does not replace it. */
  request: number;
}

/** Oldest use first. */
const entries = new Map<string, Entry>();
const inFlight = new Map<string, Promise<unknown>>();
let requests = 0;
let generation = 0;

/** A cached value, and whether it is recent enough to do without a reload. */
export interface Hit<T> {
  data: T;
  fresh: boolean;
}

/**
 * What is cached under a key.
 *
 * @param key - The resource's key.
 * @returns The value, or null when missing or too old.
 */
export function readCache<T>(key: string): Hit<T> | null {
  const entry = entries.get(key);
  if (!entry) return null;
  entries.delete(key);
  const age = Date.now() - entry.loadedAt;
  if (age > MAX_AGE_MS) return null;
  entries.set(key, entry);
  return { data: entry.data as T, fresh: age < FRESH_MS };
}

/**
 * Run a loader and keep its result, unless the cache was cleared meanwhile.
 *
 * @param key - The resource's key.
 * @param loader - Fetches the data.
 * @returns The loader's result (its failure is passed on, what was cached stays).
 */
export function loadCached<T>(key: string, loader: () => Promise<T>): Promise<T> {
  const request = ++requests;
  const started = generation;
  const loading = loader()
    .then((data) => {
      if (started === generation && request > (entries.get(key)?.request ?? 0)) {
        entries.delete(key);
        entries.set(key, { data, loadedAt: Date.now(), request });
        if (entries.size > MAX_ENTRIES) entries.delete(entries.keys().next().value as string);
      }
      return data;
    })
    .finally(() => {
      if (inFlight.get(key) === loading) inFlight.delete(key);
    });
  inFlight.set(key, loading);
  return loading;
}

/**
 * Join the load of a key already running, or start one.
 *
 * @param key - The resource's key.
 * @param loader - Fetches the data.
 * @returns The data.
 */
export function shareLoad<T>(key: string, loader: () => Promise<T>): Promise<T> {
  return (inFlight.get(key) as Promise<T> | undefined) ?? loadCached(key, loader);
}

/** Forget one resource (gone, or no longer the visitor's to see). */
export function dropCached(key: string): void {
  entries.delete(key);
}

/** Forget everything, requests still running included. */
export function clearCache(): void {
  generation += 1;
  entries.clear();
  inFlight.clear();
}
