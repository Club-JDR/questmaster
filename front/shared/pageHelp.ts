/**
 * A page's help link beside its « Visite guidée » button: a layout provides it (the admin
 * shell: the section's article of the admins' guide), `PageTour.vue` shows it on its row and
 * says so, and the page's own header then leaves it out (`AdminPageHeader.vue`).
 */
import type { ComputedRef, InjectionKey, Ref } from "vue";

export interface PageHelp {
  /** The help centre's address of the page's article, or null. */
  href: ComputedRef<string | null>;
  /** How many tours are on the page (one; two for a moment when a page replaces another): their row shows it. */
  tours: Ref<number>;
}

export const PAGE_HELP: InjectionKey<PageHelp> = Symbol("page-help");
