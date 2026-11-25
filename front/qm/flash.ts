/**
 * Messages above the page, shown by `FlashMessages.vue`. For the next page: an
 * action that leaves the page (deleting a draft) says what it did on the page it
 * lands on. At once: an error no page could word (`errorHandler.ts`).
 */

export interface Flash {
  /** "success", "warning", "danger"; anything else is info. */
  category: string;
  message: string;
  /** Where the message sends the visitor, outside the app. */
  link?: { label: string; href: string };
}

const pending: Flash[] = [];

/** Show a message on the next page the visitor goes to. */
export function flashOnNextPage(flash: Flash): void {
  pending.push(flash);
}

const listeners = new Set<(flash: Flash) => void>();

/** Show a message at once, or with the first page when nothing can show it yet. */
export function flashNow(flash: Flash): void {
  if (listeners.size) listeners.forEach((listener) => listener(flash));
  else pending.push(flash);
}

/**
 * Receive the messages to show at once.
 *
 * @param listener - Shows a message.
 * @returns Stops receiving them.
 */
export function onFlashNow(listener: (flash: Flash) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The queued messages, removed from the queue. */
export function takePendingFlashes(): Flash[] {
  return pending.splice(0);
}
