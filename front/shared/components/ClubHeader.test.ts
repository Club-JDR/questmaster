import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { h } from "vue";

import ClubHeader from "./ClubHeader.vue";

/** The header with a sub-menu in its mobile slot, attached so presses reach the document. */
function header() {
  return mount(ClubHeader, {
    props: { homeUrl: "/" },
    slots: {
      mobile: () => [
        h("li", [
          h("details", { class: "sous-menu" }, [
            h("summary", "Jeux"),
            h("ul", [h("li", [h("a", { href: "#club" }, "Le club")])]),
          ]),
        ]),
      ],
    },
    attachTo: document.body,
  });
}

function openAll(wrapper: ReturnType<typeof header>): void {
  wrapper.findAll("details").forEach((d) => d.element.setAttribute("open", ""));
}

function openCount(wrapper: ReturnType<typeof header>): number {
  return wrapper.findAll("details[open]").length;
}

describe("ClubHeader", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("closes its menus on a press outside them (pointerdown: iOS fires no click there)", () => {
    const wrapper = header();
    openAll(wrapper);

    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));

    expect(openCount(wrapper)).toBe(0);
    wrapper.unmount();
  });

  it("keeps a menu open on a press inside it", () => {
    const wrapper = header();
    openAll(wrapper);

    wrapper.find(".sous-menu summary").element.dispatchEvent(new Event("pointerdown", { bubbles: true }));

    expect(openCount(wrapper)).toBe(2);
    wrapper.unmount();
  });

  it("closes every menu when a link in one is followed, even an anchor on the page", async () => {
    const wrapper = header();
    openAll(wrapper);

    await wrapper.find(".sous-menu a").trigger("click");

    expect(openCount(wrapper)).toBe(0);
    wrapper.unmount();
  });

  it("leaves the menus open on a click that follows no link", async () => {
    const wrapper = header();
    openAll(wrapper);

    await wrapper.find(".sous-menu ul").trigger("click");

    expect(openCount(wrapper)).toBe(2);
    wrapper.unmount();
  });

  it("closes the menu on Escape and gives the focus back to its summary", async () => {
    const wrapper = header();
    openAll(wrapper);

    await wrapper.find(".sous-menu a").trigger("keydown", { key: "Escape" });

    expect(wrapper.find(".sous-menu").attributes("open")).toBeUndefined();
    expect(document.activeElement).toBe(wrapper.find(".sous-menu summary").element);
    wrapper.unmount();
  });

  it("stops listening to the document once gone", () => {
    const wrapper = header();
    openAll(wrapper);
    const details = wrapper.find(".sous-menu").element;
    wrapper.unmount();
    document.body.appendChild(details);

    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));

    expect(details.hasAttribute("open")).toBe(true);
  });
});
