import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { reactive } from "vue";

import type { GameFormValues } from "../../gameForm";
import GamePartyFields from "./GamePartyFields.vue";

function mountFields(candidateLimit: number | "", partySelection = true) {
  const values = reactive({ partySize: 4, partySelection, candidateLimit }) as GameFormValues;
  const wrapper = mount(GamePartyFields, { props: { modelValue: values } });
  const step = (label: string) => wrapper.get(`button[aria-label="${label} le maximum de candidatures"]`).trigger("click");
  return { values, wrapper, lower: () => step("Baisser"), raise: () => step("Augmenter") };
}

describe("the applicant limit", () => {
  it("shows only with the selection", () => {
    expect(mountFields("", false).wrapper.find("#candidate_limit").exists()).toBe(false);
  });

  it("starts at five applicants per seat, then goes one by one", async () => {
    const { values, lower, raise } = mountFields("");
    await lower();
    expect(values.candidateLimit).toBe("");
    await raise();
    expect(values.candidateLimit).toBe(20);
    await raise();
    expect(values.candidateLimit).toBe(21);
  });

  it("tells screen readers what the buttons changed", async () => {
    const { wrapper, lower, raise } = mountFields(4);
    const live = wrapper.get("[aria-live]");
    expect(live.text()).toBe("");
    await raise();
    expect(live.text()).toBe("5 candidatures maximum");
    await lower();
    await lower();
    expect(live.text()).toBe("Sans limite de candidatures");
    await wrapper.get('button[aria-label="Ajouter un joueur"]').trigger("click");
    expect(live.text()).toBe("5 joueur·euses");
  });

  it("takes a typed number, and nothing for no limit", async () => {
    const { values, wrapper } = mountFields("");
    const input = wrapper.get("#candidate_limit");
    await input.setValue("12");
    expect(values.candidateLimit).toBe(12);
    await input.setValue("");
    expect(values.candidateLimit).toBe("");
  });

  it("counts one seat while the number of seats is blank", async () => {
    const { values, wrapper, lower, raise } = mountFields("");
    await wrapper.get("#party_size_input").setValue("");
    expect(wrapper.get("#candidate_limit").attributes("min")).toBe("1");
    await raise();
    expect(values.candidateLimit).toBe(5);
    for (let left = 4; left >= 1; left--) await lower();
    expect(wrapper.get("[aria-live]").text()).toBe("1 candidature maximum");
    await wrapper.get('button[aria-label="Retirer un joueur"]').trigger("click");
    expect(values.partySize).toBe(1);
    expect(wrapper.get("[aria-live]").text()).toBe("1 joueur·euse");
  });

  it("is removed when lowered below the seats, and stops at 99", async () => {
    const low = mountFields(4);
    await low.lower();
    expect(low.values.candidateLimit).toBe("");
    const high = mountFields(99);
    await high.raise();
    expect(high.values.candidateLimit).toBe(99);
  });
});
