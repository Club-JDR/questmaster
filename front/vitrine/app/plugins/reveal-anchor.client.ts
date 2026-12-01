/**
 * Opens the `<details>` block an address points into (`revealAnchor`), then
 * scrolls to it: on the first load (a redirected old sub-page), after a
 * navigation to another page's anchor, on back/forward (`hashchange`), and on a
 * same-page anchor click (the hash may not change: the same entry twice).
 */
function show(hash: string): void {
  const target = revealAnchor(hash);
  if (target) target.scrollIntoView({ block: "start" });
}

export default defineNuxtPlugin((nuxtApp) => {
  const router = useRouter();

  nuxtApp.hook("page:finish", () => {
    const { hash } = router.currentRoute.value;
    if (hash) void nextTick(() => show(hash));
  });
  window.addEventListener("hashchange", () => show(window.location.hash));
  document.addEventListener("click", (event) => {
    const anchor = (event.target as Element | null)?.closest?.("a");
    const href = anchor?.getAttribute("href");
    if (!href?.startsWith("#") || event.defaultPrevented) return;
    // After the browser's own jump, which a folded target defeats.
    setTimeout(() => show(href));
  });
});
