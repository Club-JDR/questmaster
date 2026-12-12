import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { computed, defineComponent, h } from "vue";

import SiteNavLinks from "../app/components/SiteNavLinks.vue";

// What Nuxt auto-imports into the component's script.
beforeEach(() => {
  vi.stubGlobal("computed", computed);
  vi.stubGlobal("useRoute", () => ({ path: "/jeux/cthulhu/" }));
});
afterEach(() => {
  vi.unstubAllGlobals();
});

const SiteLink = defineComponent({
  props: { to: { type: String, required: true }, current: Boolean },
  setup: (props, { slots }) => () =>
    h("a", { href: props.to, "aria-current": props.current ? "page" : undefined }, slots.default?.()),
});

const LAYOUT = {
  menu: [
    {
      path: "/jeux/",
      label: "Jeux",
      children: [{ path: "/jeux/cthulhu/", label: "Donjons & Dragons 5ème Édition" }],
    },
    { path: "/liens/", label: "Liens", children: [] },
  ],
  questmaster_url: "https://questmaster.example",
  discord_url: "https://discord.example",
  membership: null,
};

function links(mobile: boolean) {
  return mount(SiteNavLinks, {
    props: { layout: LAYOUT as never, mobile },
    global: { components: { SiteLink } },
  });
}

describe("the site's menu items", () => {
  it("opens a sub-menu as a drop-down wide enough for long labels on a wide screen", () => {
    const menu = links(false);

    expect(menu.find("details ul").classes()).toEqual(["w-max", "min-w-60", "max-w-80", "p-2"]);
    expect(menu.find("summary").classes()).toContain("club-current");
    expect(menu.find('a[href="/jeux/cthulhu/"]').attributes("aria-current")).toBe("page");
    expect(menu.find(".menu-discord").exists()).toBe(false);
  });

  it("wraps a sub-menu within the hamburger panel, and adds the Discord link", () => {
    const menu = links(true);

    expect(menu.find("details ul").classes()).toEqual(["whitespace-normal"]);
    expect(menu.find(".menu-discord a").attributes("href")).toBe(LAYOUT.discord_url);
  });
});
