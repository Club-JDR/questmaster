import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import ViewSwitch from "./ViewSwitch.vue";

const Empty = { template: "<div />" };

async function routed() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:any(.*)*", component: Empty }],
  });
  await router.push("/stats/");
  await router.isReady();
  return router;
}

describe("ViewSwitch", () => {
  it("draws URL views as links in a nav, the current one marked", async () => {
    const router = await routed();
    const wrapper = mount(ViewSwitch, {
      props: {
        label: "Période",
        modelValue: "year",
        items: [
          { key: "month", label: "Mois", to: { query: { period: "month" } } },
          { key: "year", label: "Année", icon: "ph-calendar", to: { query: { period: "year" } } },
        ],
      },
      global: { plugins: [router] },
    });

    const nav = wrapper.get("nav.view-switch");
    expect(nav.attributes("aria-label")).toBe("Période");
    const links = nav.findAll("a.view-switch-item");
    expect(links.map((link) => link.text())).toEqual(["Mois", "Année"]);
    expect(links[0]!.attributes("aria-current")).toBeUndefined();
    expect(links[1]!.attributes("aria-current")).toBe("page");
    expect(links[1]!.get("i.ph-calendar").attributes("aria-hidden")).toBe("true");
    expect(wrapper.find("fieldset").exists()).toBe(false);

    await links[0]!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query.period).toBe("month");
  });

  it("draws a local choice as radios under a legend, bound to v-model", async () => {
    const wrapper = mount(ViewSwitch, {
      props: {
        label: "Base de calcul",
        modelValue: "parties",
        "onUpdate:modelValue": (value: string) => wrapper.setProps({ modelValue: value }),
        items: [
          { key: "parties", label: "Par annonce" },
          { key: "sessions", label: "Par session" },
        ],
      },
    });

    expect(wrapper.find("nav").exists()).toBe(false);
    expect(wrapper.get("fieldset.view-switch legend").text()).toBe("Base de calcul");
    const radios = wrapper.findAll<HTMLInputElement>("input[type=radio]");
    // One group: the arrows move between them, one tab stop.
    expect(new Set(radios.map((radio) => radio.attributes("name"))).size).toBe(1);
    expect(radios.map((radio) => radio.element.checked)).toEqual([true, false]);

    await radios[1]!.setValue();
    expect(wrapper.emitted("update:modelValue")).toEqual([["sessions"]]);
    expect(radios.map((radio) => radio.element.checked)).toEqual([false, true]);
  });

  it("is the only way to choose a view (charte, « Composants »)", () => {
    const sources = import.meta.glob<string>(["../../qm/**/*.vue", "../**/*.vue", "!**/node_modules/**"], {
      eager: true,
      query: "?raw",
      import: "default",
    });
    expect(Object.keys(sources).length).toBeGreaterThan(100);
    const offending = Object.entries(sources)
      .filter(([path]) => !path.endsWith("/ViewSwitch.vue"))
      .flatMap(([path, source]) => {
        const classes = [...source.matchAll(/:?class="([^"]*)"/g)].map((match) => match[1]!);
        return [
          // daisyUI tabs: their chosen tab differs from the others by 1.1:1.
          ...classes.filter((value) => /\b(tabs|tabs-box|tabs-border|tabs-lift|tab-active)\b/.test(value)),
          // A hand-made switch: a joined button that is pressed or current, a button that is the current page.
          ...[...source.matchAll(/<[a-zA-Z][^>]*\bjoin-item\b[^>]*\baria-(?:pressed|current)\b[^>]*>/g)].map(
            (match) => match[0],
          ),
          ...[...source.matchAll(/<[a-zA-Z][^>]*\bclass="[^"]*\bbtn\b[^>]*\s:aria-current="[^"]*'page'[^>]*>/g)].map(
            (match) => match[0],
          ),
          // Placed as the heading it changes: never pushed to the end of a row, never centred under
          // an admin page's left-aligned header.
          ...[...source.matchAll(/<ViewSwitch[^>]*\b(?:ml-auto|ms-auto|justify-end)\b[^>]*>/g)].map((match) => match[0]),
          ...(source.includes("<AdminPageHeader")
            ? [...source.matchAll(/justify-center[^>]*>\s*<ViewSwitch/g)].map((match) => match[0])
            : []),
        ].map((found) => `${path}: ${found}`);
      });
    expect(offending).toEqual([]);
  });

  it("shrinks when compact and keeps the caller's classes", () => {
    const wrapper = mount(ViewSwitch, {
      props: { label: "Rôle", modelValue: "a", compact: true, items: [{ key: "a", label: "A" }] },
      attrs: { class: "mb-4" },
    });
    expect(wrapper.classes()).toEqual(expect.arrayContaining(["view-switch", "view-switch-compact", "mb-4"]));
  });
});
