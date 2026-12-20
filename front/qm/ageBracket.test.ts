import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@shared/api/client";

import { staffBracket } from "./ageBracket";
import AgeBracketCard from "./components/admin/AgeBracketCard.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
afterEach(() => vi.clearAllMocks());

const age = (bracket: string | null) => ({ bracket, shown: false, set_at: null, pending: false });

describe("a member's age bracket in the admin", () => {
  it("records one of the two, and words a refusal", async () => {
    apiGet.mockResolvedValue(age("25-34"));
    apiSend.mockRejectedValue(new ApiError(403, "OWN_AGE_BRACKET", "nope"));
    const wrapper = mount(AgeBracketCard, { props: { userId: "123456789012345678" } });
    await flushPromises();
    expect((wrapper.get("select").element as HTMLSelectElement).value).toBe("18+");

    await wrapper.get("select").setValue("15-17");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/users/{userId}/age-bracket/",
      { userId: "123456789012345678" },
      { bracket: "15-17" },
    );
    expect(wrapper.text()).toContain("Votre propre tranche");
  });

  it("folds a finer bracket into the adults'", () => {
    expect([staffBracket(null), staffBracket("15-17"), staffBracket("45+")]).toEqual([null, "15-17", "18+"]);
  });
});
