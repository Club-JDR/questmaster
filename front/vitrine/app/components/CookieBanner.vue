<script setup lang="ts">
/**
 * The cookie banner (CNIL): GA4 audience measurement, "Refuser" exactly as
 * visible as "Accepter", nothing pre-ticked, a link to the privacy page.
 * Shown until the visitor answers (asked again after six months) or when
 * reopened from the footer. Client-only (SiteFrame): without JavaScript there
 * is no tag to consent to, and no dead buttons.
 *
 * Not a dialog and no focus trap: a fixed band at the bottom of the screen,
 * first after the skip link in the tab order. While it shows, its height pads
 * the page and the scroll (`--bandeau-cookies`), so it never hides the end of
 * the page, and an element focused under it is scrolled above it (WCAG 2.4.11:
 * browsers do not all honour `scroll-padding` when focus moves).
 */
const { enabled, choice, reopened, choose } = useConsent();
const shown = computed(() => enabled && (choice.value === null || reopened.value));

const band = ref<HTMLElement | null>(null);
let opener: HTMLElement | null = null;
let observer: ResizeObserver | null = null;

function pad(height: number): void {
  document.documentElement.style.setProperty("--bandeau-cookies", `${height}px`);
}

function unhide(event: FocusEvent): void {
  const target = event.target;
  if (!band.value || !(target instanceof Element) || band.value.contains(target)) return;
  const overlap = target.getBoundingClientRect().bottom - band.value.getBoundingClientRect().top;
  if (overlap > 0) window.scrollBy({ top: overlap + 8, behavior: "instant" });
}

watch(band, (element) => {
  observer?.disconnect();
  observer = null;
  document.removeEventListener("focusin", unhide);
  if (!element) {
    pad(0);
    return;
  }
  observer = new ResizeObserver(() => pad(element.offsetHeight));
  observer.observe(element);
  document.addEventListener("focusin", unhide);
});

// Reopened from the footer: focus the banner, and give it back once answered.
watch(reopened, async (open) => {
  if (!open) return;
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  await nextTick();
  band.value?.focus();
});

function answer(value: Consent): void {
  choose(value);
  opener?.focus();
  opener = null;
}

onBeforeUnmount(() => {
  observer?.disconnect();
  document.removeEventListener("focusin", unhide);
  pad(0);
});
</script>

<template>
  <section
    v-if="shown"
    ref="band"
    class="bandeau-cookies"
    aria-labelledby="bandeau-cookies-titre"
    tabindex="-1"
  >
    <div class="bandeau-cookies-texte">
      <p id="bandeau-cookies-titre" class="font-bold">Mesure d'audience</p>
      <p>
        Avec votre accord, nous utilisons Google Analytics pour savoir quelles pages vous sont
        utiles. Sans accord, aucun cookie de mesure n'est déposé. Vous pourrez changer d'avis à tout
        moment depuis le pied de page.
        <NuxtLink to="/confidentialite/">En savoir plus</NuxtLink>
      </p>
      <p v-if="reopened && choice" class="bandeau-cookies-choix">
        Votre choix actuel : {{ choice === "accepte" ? "accepté" : "refusé" }}.
      </p>
    </div>
    <div class="bandeau-cookies-boutons">
      <button type="button" class="btn btn-sm btn-contour" @click="answer('refuse')">
        Refuser
      </button>
      <button type="button" class="btn btn-sm btn-contour" @click="answer('accepte')">
        Accepter
      </button>
    </div>
  </section>
</template>
