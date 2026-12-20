import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@shared/api/client";

import ProfileFactsDialog from "./ProfileFactsDialog.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
afterEach(() => vi.clearAllMocks());

const age = (bracket: string | null, shown = false, pending = false) => ({ bracket, shown, set_at: null, pending });
const NO_FACTS = { gender: null, gender_shown: false, experience: null, experience_shown: false };

/** The dialog open on saved values; the age bracket is answered back with `answer`. */
async function mountDialog(saved: ReturnType<typeof age>, facts: object = NO_FACTS, answer = saved) {
  apiGet.mockImplementation(async (path: string) => (path === "/users/me/age-bracket/" ? saved : facts));
  apiSend.mockImplementation(async (_m: string, path: string, _p: unknown, body: unknown) =>
    path === "/users/me/age-bracket/" ? answer : body,
  );
  const wrapper = mount(ProfileFactsDialog, { props: { open: true } });
  await flushPromises();
  return wrapper;
}

const toggle = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll("label").find((label) => label.text().startsWith(text))?.find("input");

async function submit(wrapper: VueWrapper): Promise<void> {
  await wrapper.get("form.space-y-5").trigger("submit");
  await flushPromises();
}

describe("ProfileFactsDialog", () => {
  it("saves the gender and the experience, the age bracket left alone when unchanged", async () => {
    const wrapper = await mountDialog(age(null));
    const slider = wrapper.get("#profile_experience");
    expect(slider.attributes("aria-valuetext")).toBe("Non renseignée");
    expect(toggle(wrapper, "Afficher mon expérience")!.attributes("disabled")).toBeDefined();

    await slider.setValue("3");
    expect(slider.attributes("aria-valuetext")).toBe("Habitué·e");
    await toggle(wrapper, "Afficher mon expérience")!.setValue(true);
    await wrapper.get("#profile_gender").setValue("non_binary");
    await submit(wrapper);

    expect(apiSend.mock.calls).toEqual([
      ["put", "/users/me/profile-facts/", {}, { gender: "non_binary", gender_shown: false, experience: 3, experience_shown: true }],
    ]);
    expect(wrapper.emitted("saved")).toEqual([["Infos mises à jour."]]);
    expect(wrapper.emitted("update:open")).toEqual([[false]]);
  });

  it("removes a fact, which is then no longer shown", async () => {
    const wrapper = await mountDialog(age("18+"), { gender: "man", gender_shown: true, experience: 5, experience_shown: true });
    await wrapper.get("#profile_gender").setValue("");
    await wrapper.get("#profile_experience").setValue("0");
    await submit(wrapper);
    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/profile-facts/", {}, NO_FACTS);
  });

  it("lets an adult give a finer bracket and show it", async () => {
    const wrapper = await mountDialog(age("18+"), NO_FACTS, age("25-34", true));
    await wrapper.get("#age_bracket").setValue("25-34");
    await toggle(wrapper, "Afficher ma tranche d'âge")!.setValue(true);
    await submit(wrapper);
    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/age-bracket/", {}, { bracket: "25-34", shown: true });
    expect(wrapper.emitted("saved")).toEqual([["Infos mises à jour."]]);
  });

  it("only asks the admins when one says they are 15-17", async () => {
    const wrapper = await mountDialog(age("18+", true), NO_FACTS, age("18+", false, true));
    await wrapper.get("#age_bracket").setValue("15-17");
    expect(wrapper.get("#age_bracket_hint").text()).toContain("vérifiera");
    expect(toggle(wrapper, "Afficher ma tranche d'âge")).toBeUndefined();
    await submit(wrapper);
    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/age-bracket/", {}, { bracket: "15-17", shown: false });
    expect(wrapper.emitted("saved")![0]![0]).toContain("Les admins vérifieront");
  });

  it("lets a 15-17 say they turned 18, and never show it", async () => {
    const wrapper = await mountDialog(age("15-17"), NO_FACTS, age("15-17", false, true));
    const options = wrapper.get("#age_bracket").findAll("option").map((option) => option.text());
    expect(options).toEqual(["15-17 ans", "18 ans et plus"]);
    expect(toggle(wrapper, "Afficher ma tranche d'âge")).toBeUndefined();

    await wrapper.get("#age_bracket").setValue("18+");
    await submit(wrapper);
    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/age-bracket/", {}, { bracket: "18+", shown: false });
  });

  it("tells what was asked while the admins check, the rest still open to change", async () => {
    const wrapper = await mountDialog(age("15-17", false, true));
    expect(wrapper.text()).toContain("dans la tranche 18 ans et plus");
    expect(wrapper.find("#age_bracket").exists()).toBe(false);
    await wrapper.get("#profile_experience").setValue("1");
    await submit(wrapper);
    expect(apiSend).toHaveBeenCalledTimes(1);
  });

  it("stays open on a failure, and words it", async () => {
    const wrapper = await mountDialog(age("18+"));
    apiSend.mockRejectedValue(new ApiError(403, "VIEWING_AS", "nope"));
    await submit(wrapper);
    expect(wrapper.get("[role=alert]").text()).toContain("Quittez l'incarnation");
    expect(wrapper.emitted("update:open")).toBeUndefined();
  });
});
