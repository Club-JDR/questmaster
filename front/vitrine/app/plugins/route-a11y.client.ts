/**
 * What a full page load gives for free and client-side navigation must redo
 * (WCAG 2.4.3, 4.1.3): after a navigation to another page, focus moves to its
 * main heading and the change is announced (the frame's live region). A link
 * to an anchor (`/#club`) keeps the browser's scroll to it instead.
 */
export default defineNuxtPlugin((nuxtApp) => {
  const router = useRouter();
  let shownPath = router.currentRoute.value.path;

  nuxtApp.hook("page:finish", () => {
    const route = router.currentRoute.value;
    if (route.path === shownPath) return;
    shownPath = route.path;
    if (route.hash) return;
    void nextTick(() => {
      const heading = document.querySelector<HTMLElement>("main h1");
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      }
      const region = document.getElementById("annonce-route");
      if (region) region.textContent = `Page chargée : ${heading?.textContent?.trim() ?? ""}`;
    });
  });
});
