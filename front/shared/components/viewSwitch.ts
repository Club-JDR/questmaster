import type { RouteLocationRaw } from "vue-router";

/** One view a `ViewSwitch` offers. */
export interface ViewSwitchItem<K extends string = string> {
  key: K;
  label: string;
  /** A Phosphor icon class (`ph-…`), drawn before the label. */
  icon?: string;
  /** Where the view is, when the choice lives in the URL. */
  to?: RouteLocationRaw;
}
