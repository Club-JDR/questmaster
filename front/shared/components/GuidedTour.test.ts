import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TourStep } from "../tour";
import GuidedTour from "./GuidedTour.vue";

const STEPS: TourStep[] = [
  { target: "first", title: "Premier", text: "Texte un" },
  { target: "second", title: "Deuxième", text: "Texte deux" },
  { target: "missing", title: "Absent", text: "Pas de cible sur la page" },
];

function stubReducedMotion(reduce: boolean): void {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: reduce && query.includes("reduce"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  })) as unknown as typeof window.matchMedia;
}

type Wrapper = ReturnType<typeof mount<typeof GuidedTour>>;

/** Mount the tour and let it pick its steps (it does on mount, once the page is there). */
async function mountTour(
  steps: TourStep[] = STEPS,
  props: { autoplay?: boolean } = {},
): Promise<Wrapper> {
  const wrapper = mount(GuidedTour, {
    props: { steps, ...props },
    attachTo: document.body,
  });
  await wrapper.vm.$nextTick();
  return wrapper;
}

function button(wrapper: Wrapper, label: string) {
  return wrapper.findAll("button").find((candidate) => candidate.text().includes(label))!;
}

function text(wrapper: Wrapper): string {
  return wrapper.get("#guided-tour-text p").text();
}

beforeEach(() => {
  vi.useFakeTimers();
  // jsdom has no layout: an element counts as shown unless marked data-hidden.
  Element.prototype.scrollIntoView = vi.fn();
  Element.prototype.getClientRects = function (this: Element) {
    return (this.hasAttribute("data-hidden") ? [] : [{}]) as unknown as DOMRectList;
  };
  stubReducedMotion(false);
  document.body.innerHTML = `
    <div data-tour="first">Première zone</div>
    <div data-tour="second">Deuxième zone</div>
  `;
});

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("GuidedTour", () => {
  it("shows the first step and counts the steps", async () => {
    const wrapper = await mountTour(STEPS, { autoplay: false });
    expect(wrapper.get("#guided-tour-title").text()).toBe("Premier");
    expect(wrapper.text()).toContain("Étape 1 sur 3");
    expect(wrapper.find('[data-testid="tour-spotlight"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it("moves on with Suivant and back with Précédent", async () => {
    const wrapper = await mountTour(STEPS, { autoplay: false });
    await button(wrapper, "Suivant").trigger("click");
    expect(text(wrapper)).toBe("Texte deux");
    await button(wrapper, "Précédent").trigger("click");
    expect(text(wrapper)).toBe("Texte un");
    wrapper.unmount();
  });

  it("plays by itself, a step at a time, until paused", async () => {
    const wrapper = await mountTour();
    vi.advanceTimersByTime(5_000);
    await wrapper.vm.$nextTick();
    expect(text(wrapper)).toBe("Texte deux");

    await wrapper.get('button[aria-label="Mettre la visite en pause"]').trigger("click");
    vi.advanceTimersByTime(60_000);
    await wrapper.vm.$nextTick();
    expect(text(wrapper)).toBe("Texte deux");
    wrapper.unmount();
  });

  it("leaves a long step on screen longer", async () => {
    const long = "Un texte long. ".repeat(15);
    const wrapper = await mountTour([
      { target: "first", title: "Long", text: long },
      { target: "second", title: "Suite", text: "Fin" },
    ]);
    vi.advanceTimersByTime(5_000);
    await wrapper.vm.$nextTick();
    expect(wrapper.get("#guided-tour-title").text()).toBe("Long");
    vi.advanceTimersByTime(10_000);
    await wrapper.vm.$nextTick();
    expect(wrapper.get("#guided-tour-title").text()).toBe("Suite");
    wrapper.unmount();
  });

  it("starts paused for a member who asks for reduced motion", async () => {
    stubReducedMotion(true);
    const wrapper = await mountTour();
    vi.advanceTimersByTime(60_000);
    await wrapper.vm.$nextTick();
    expect(text(wrapper)).toBe("Texte un");
    expect(wrapper.find('button[aria-label="Reprendre la lecture automatique"]').exists()).toBe(
      true,
    );
    wrapper.unmount();
  });

  it("leaves out an optional step whose element is not on the page", async () => {
    const wrapper = await mountTour([...STEPS.slice(0, 2), { ...STEPS[2]!, optional: true }], {
      autoplay: false,
    });
    expect(wrapper.text()).toContain("Étape 1 sur 2");
    wrapper.unmount();
  });

  it("still explains a required step whose element is missing, with no spotlight", async () => {
    const wrapper = await mountTour(STEPS, { autoplay: false });
    await button(wrapper, "Suivant").trigger("click");
    await button(wrapper, "Suivant").trigger("click");
    expect(text(wrapper)).toBe("Pas de cible sur la page");
    expect(wrapper.find('[data-testid="tour-spotlight"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("points at the fallback when the target is hidden (a menu on a phone)", async () => {
    document.body.innerHTML = `
      <summary data-tour="nav-menu" data-hidden>Annonces</summary>
      <summary data-tour="nav-burger">Menu</summary>
    `;
    const wrapper = await mountTour(
      [
        {
          target: "nav-menu",
          fallback: "nav-burger",
          optional: true,
          title: "Menu",
          text: "Les menus",
        },
      ],
      { autoplay: false },
    );
    expect(wrapper.text()).toContain("Étape 1 sur 1");
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
    expect(wrapper.find('[data-testid="tour-spotlight"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it("ends with Terminer on the last step, and with Escape anywhere", async () => {
    const wrapper = await mountTour(STEPS, { autoplay: false });
    await button(wrapper, "Suivant").trigger("click");
    await button(wrapper, "Suivant").trigger("click");
    await button(wrapper, "Terminer").trigger("click");
    expect(wrapper.emitted("close")).toHaveLength(1);
    wrapper.unmount();

    const again = await mountTour(STEPS, { autoplay: false });
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(again.emitted("close")).toHaveLength(1);
    again.unmount();
  });

  it("closes at once when no step can be shown", async () => {
    const wrapper = await mountTour([
      { target: "missing", optional: true, title: "Rien", text: "-" },
    ]);
    expect(wrapper.emitted("close")).toHaveLength(1);
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false);
    wrapper.unmount();
  });
});
