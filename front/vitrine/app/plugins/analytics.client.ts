/**
 * Loads GA4 only once the visitor accepts, and withdraws it when they refuse
 * later (footer's "Gérer les cookies"). Page changes are counted by GA4's
 * enhanced measurement (browser history events): no router hook here.
 */
export default defineNuxtPlugin(() => {
  const measurementId = useRuntimeConfig().public.gaId;
  if (!measurementId) return;
  const { choice } = useConsent();

  watch(
    choice,
    (answer, previous) => {
      if (answer === "accepte") enableAnalytics(window, measurementId);
      else if (previous === "accepte") disableAnalytics(window);
    },
    { immediate: true },
  );
});
