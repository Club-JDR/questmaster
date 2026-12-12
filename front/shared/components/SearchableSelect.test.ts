import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

import SearchableSelect from "./SearchableSelect.vue";

const OPTIONS = [
  { value: "1", label: "Appel de Cthulhu" },
  { value: "2", label: "Donjons & Dragons" },
  { value: "3", label: "Rêve de Dragon" },
];

function mountSelect(modelValue = "") {
  const wrapper = mount(SearchableSelect, {
    props: {
      inputId: "pick",
      options: OPTIONS,
      required: true,
      modelValue,
      "onUpdate:modelValue": (value: string) => wrapper.setProps({ modelValue: value }),
    },
    attachTo: document.body,
  });
  return wrapper;
}

const labels = (wrapper: ReturnType<typeof mountSelect>) => wrapper.findAll('[role="option"]').map((o) => o.text());
const input = (wrapper: ReturnType<typeof mountSelect>) => wrapper.get("input").element as HTMLInputElement;

afterEach(() => {
  document.body.innerHTML = "";
});

describe("SearchableSelect", () => {
  it("shows the chosen option's name, and the whole list on focus", async () => {
    const wrapper = mountSelect("2");
    expect(input(wrapper).value).toBe("Donjons & Dragons");

    await wrapper.get("input").trigger("focus");
    expect(wrapper.get("input").attributes("aria-expanded")).toBe("true");
    expect(labels(wrapper)).toHaveLength(3);
  });

  it("filters ignoring accents and case, and picks with the keyboard", async () => {
    const wrapper = mountSelect();
    await wrapper.get("input").setValue("reve");
    expect(labels(wrapper)).toEqual(["Rêve de Dragon"]);

    await wrapper.get("input").trigger("keydown", { key: "Enter" });
    expect(wrapper.props("modelValue")).toBe("3");
    expect(input(wrapper).value).toBe("Rêve de Dragon");
    expect(wrapper.get("input").attributes("aria-expanded")).toBe("false");
  });

  it("picks with a click", async () => {
    const wrapper = mountSelect();
    await wrapper.get("input").setValue("dragon");
    expect(labels(wrapper)).toEqual(["Donjons & Dragons", "Rêve de Dragon"]);

    await wrapper.get('[role="option"] a').trigger("mousedown");
    expect(wrapper.props("modelValue")).toBe("2");
  });

  it("is invalid while the text names no option, and says nothing matches", async () => {
    const wrapper = mountSelect("1");
    await wrapper.get("input").setValue("zzz");
    expect(wrapper.props("modelValue")).toBe("");
    expect(labels(wrapper)).toEqual([]);
    expect(wrapper.text()).toContain("Aucun résultat");
    expect(input(wrapper).validity.customError).toBe(true);

    await wrapper.get("input").setValue("appel de cthulhu");
    expect(wrapper.props("modelValue")).toBe("1");
    expect(input(wrapper).validity.valid).toBe(true);
  });

  it("empties when its parent clears the value, and shows a value set from outside", async () => {
    const wrapper = mountSelect();
    await wrapper.get("input").setValue("reve");
    await wrapper.get("input").trigger("keydown", { key: "Enter" });
    await wrapper.setProps({ modelValue: "" });
    expect(input(wrapper).value).toBe("");

    await wrapper.setProps({ modelValue: "3" });
    expect(input(wrapper).value).toBe("Rêve de Dragon");
  });

  it("keeps unmatched text as typed", async () => {
    const wrapper = mountSelect();
    await wrapper.get("input").setValue("drag");
    expect(input(wrapper).value).toBe("drag");
  });

  it("closes on Escape", async () => {
    const wrapper = mountSelect();
    await wrapper.get("input").trigger("focus");
    await wrapper.get("input").trigger("keydown", { key: "Escape" });
    expect(wrapper.get("input").attributes("aria-expanded")).toBe("false");
  });
});
