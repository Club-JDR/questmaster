/** One step of a guided tour (see `GuidedTour.vue` and `qm/tours.ts`). */
export interface TourStep {
  /**
   * The `data-tour` value of the element the step points at. Several elements
   * may carry it (the desktop and phone copies of a menu): the first one shown
   * is used. Without a target, the step is a plain message.
   */
  target?: string;
  /** Pointed at when no `target` is shown (on a phone, the burger menu). */
  fallback?: string;
  /** Left out of the tour when the page has none of its elements (a button only some see). */
  optional?: boolean;
  title: string;
  text: string;
  /** A side remark, shown under the text. */
  note?: string;
  /** Something to be careful about, shown under the text. */
  warning?: string;
}
