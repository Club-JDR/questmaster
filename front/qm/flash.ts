/**
 * Messages for the next page, the front's `flash()`: an action that leaves
 * the page (deleting a draft) says what it did on the page it lands on.
 * `FlashMessages.vue` shows them after the next navigation.
 */

import type { Flash } from "@shared/config";

const pending: Flash[] = [];

/** Show a message on the next page the visitor goes to. */
export function flashOnNextPage(flash: Flash): void {
  pending.push(flash);
}

/** The queued messages, removed from the queue. */
export function takePendingFlashes(): Flash[] {
  return pending.splice(0);
}
