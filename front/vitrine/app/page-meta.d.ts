// What a page declares with definePageMeta(), read by the frame (SiteFrame.vue).
declare module "#app" {
  interface PageMeta {
    /** Shown from a signed preview link: the frame shows the preview banner. */
    apercu?: boolean;
  }
}

export {};
