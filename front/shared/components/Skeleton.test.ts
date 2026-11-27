import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import LoadStatus from "./LoadStatus.vue";
import SkeletonField from "./SkeletonField.vue";
import SkeletonForm from "./SkeletonForm.vue";
import SkeletonTable from "./SkeletonTable.vue";

describe("SkeletonTable", () => {
  it("draws the table's own rows, its last column the row's buttons", () => {
    const wrapper = mount(SkeletonTable, { props: { rows: 3, columns: 5 } });
    expect(wrapper.get("table").classes()).toContain("table");
    expect(wrapper.findAll("thead th")).toHaveLength(5);
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
    expect(wrapper.get("tbody tr").findAll("td")).toHaveLength(5);
    const buttons = wrapper.get("tbody tr td:last-child");
    expect(buttons.classes()).toContain("text-right");
    expect(buttons.get(".skeleton").classes()).toContain("h-6");
  });

  it("draws compact rows, two-line first cells, no buttons, or only the table", () => {
    const wrapper = mount(SkeletonTable, {
      props: { rows: 2, columns: 3, small: true, twoLine: true, actions: false, bare: true },
    });
    expect(wrapper.get("table").classes()).toContain("table-sm");
    expect(wrapper.classes()).not.toContain("card");
    expect(wrapper.get("tbody tr td:first-child").findAll(".skeleton")).toHaveLength(2);
    expect(wrapper.get("tbody tr td:last-child").classes()).not.toContain("text-right");
  });
});

describe("SkeletonForm", () => {
  it("draws its fields, then the two footer buttons on the right", () => {
    const wrapper = mount(SkeletonForm, { props: { fields: ["input", "textarea", "toggle"] } });
    expect(wrapper.classes()).toContain("max-w-xl");
    expect(wrapper.findAllComponents(SkeletonField).map((field) => field.props("shape"))).toEqual([
      "input",
      "textarea",
      "toggle",
    ]);
    expect(wrapper.get(".justify-end").findAll(".skeleton")).toHaveLength(2);
  });

  it("draws only the submit button, or none, and a wide card", () => {
    const submit = mount(SkeletonForm, { props: { footer: "submit", wide: true } });
    expect(submit.classes()).not.toContain("max-w-xl");
    expect(submit.get(".justify-end").findAll(".skeleton")).toHaveLength(1);
    expect(mount(SkeletonForm, { props: { footer: "none" } }).find(".justify-end").exists()).toBe(false);
  });
});

describe("SkeletonField", () => {
  it.each([
    ["input", "h-10"],
    ["picker", "h-10"],
    ["textarea", "h-25"],
    ["editor", "h-56"],
  ] as const)("draws a %s's label and control", (shape, height) => {
    const wrapper = mount(SkeletonField, { props: { shape } });
    expect(wrapper.get(`.skeleton.${height}`).classes()).toContain("w-full");
    expect(wrapper.findAll(".skeleton")).toHaveLength(shape === "picker" ? 3 : 2);
  });
});

describe("LoadStatus's skeleton slot", () => {
  it("draws the page's own shape, hidden from assistive tech, only while loading", async () => {
    const wrapper = mount(LoadStatus, {
      props: { state: "loading", loading: "Chargement…" },
      slots: { skeleton: '<div class="skeleton own"></div>' },
    });
    expect(wrapper.get('[role="status"]').classes()).toContain("sr-only");
    expect(wrapper.get(".skeleton-page").attributes("aria-hidden")).toBe("true");
    expect(wrapper.find(".own").exists()).toBe(true);
    await wrapper.setProps({ state: "ready" });
    expect(wrapper.find(".own").exists()).toBe(false);
  });
});
