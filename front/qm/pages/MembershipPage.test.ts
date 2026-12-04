import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";

import { REASON_TEXT } from "../membership";
import MembershipPage from "./MembershipPage.vue";
import MembershipReturnPage from "./MembershipReturnPage.vue";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiPost: (...args: unknown[]) => apiPost(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

const TIER = {
  id: 1,
  season: 2027,
  label: "Adhésion",
  price_cents: 1500,
  description: "- Voter à l'AG",
  description_html: "<ul><li>Voter à l'AG</li></ul>",
  rules_url: "https://discord.com/channels/1/2/3",
  site_text: "Les adhésions {saison} sont ouvertes.",
  is_active: true,
  has_discord_role: true,
};
const OPEN = {
  season: 2027,
  tier: TIER,
  membership: null,
  reasons: [],
  donation_max_cents: 100000,
};

/** Fill the steps up to the summary: rules accepted, identity, then the donation. */
async function walkToSummary(
  wrapper: ReturnType<typeof mount>,
  donation: () => Promise<void> = async () => {},
  rules: () => void = () => {},
): Promise<void> {
  const next = async () => {
    await wrapper.get("form").trigger("submit");
    await flushPromises();
  };
  await next(); // what it gives
  rules();
  await wrapper.get("input[type=checkbox]").setValue(true);
  await next();
  await wrapper.get("#first_name").setValue("Ada");
  await wrapper.get("#last_name").setValue("Lovelace");
  await wrapper.get("#email").setValue("ada@example.org");
  await next();
  await donation();
  await next();
}
const MEMBERSHIP = {
  id: 3,
  season: 2027,
  status: "active",
  first_name: "Ada",
  last_name: "Lovelace",
  email: "ada@example.org",
  activated_at: "2027-01-04T18:12:00+00:00",
  expires_on: "2027-12-31",
};

async function mountAt(path: string, component: typeof MembershipPage): Promise<ReturnType<typeof mount>> {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/adherer/", component: MembershipPage },
      { path: "/adherer/merci/", component: MembershipReturnPage },
    ],
  });
  await router.push(path);
  const wrapper = mount(component, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

describe("MembershipPage", () => {
  const assign = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("location", { ...window.location, assign });
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.resetAllMocks();
  });

  it("walks the steps, then goes to HelloAsso", async () => {
    apiGet.mockResolvedValue(OPEN);
    apiPost.mockResolvedValue({ redirect_url: "https://ha/pay" });
    const wrapper = await mountAt("/adherer/", MembershipPage);

    expect(wrapper.html()).toContain("<li>Voter à l'AG</li>");
    expect(wrapper.text()).toContain("15,00");
    await walkToSummary(wrapper);
    expect(wrapper.get("[aria-current=step]").text()).toBe("Récapitulatif");
    expect(wrapper.text()).toContain("Au nom de Ada Lovelace");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiPost).toHaveBeenCalledWith(
      "/memberships/me/checkout/",
      {},
      { first_name: "Ada", last_name: "Lovelace", email: "ada@example.org", accepts_rules: true, donation_cents: 0 },
    );
    expect(assign).toHaveBeenCalledWith("https://ha/pay");
  });

  it("links the internal rules and adds a donation to the total", async () => {
    apiGet.mockResolvedValue(OPEN);
    apiPost.mockResolvedValue({ redirect_url: "https://ha/pay" });
    const wrapper = await mountAt("/adherer/", MembershipPage);

    await walkToSummary(
      wrapper,
      async () => {
        await wrapper.get("input[value=other]").setValue(true);
        await wrapper.get("#donation_other").setValue("7,50");
      },
      () => expect(wrapper.get("a[target=_blank]").attributes("href")).toBe("https://discord.com/channels/1/2/3"),
    );

    expect(wrapper.text()).toContain("Don au club");
    expect(wrapper.text()).toContain("22,50");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(apiPost.mock.calls[0]![2]).toMatchObject({ donation_cents: 750 });
  });

  it("keeps the member on the donation step with an invalid amount", async () => {
    apiGet.mockResolvedValue(OPEN);
    const wrapper = await mountAt("/adherer/", MembershipPage);

    await walkToSummary(wrapper, async () => {
      await wrapper.get("input[value=other]").setValue(true);
      await wrapper.get("#donation_other").setValue("abc");
    });

    expect(wrapper.get("[aria-current=step]").text()).toBe("Don");
    expect(wrapper.get("#donation_error").text()).toContain("Indiquez un montant");
  });

  it("sends the member back to the field HelloAsso refused", async () => {
    apiGet.mockResolvedValue(OPEN);
    apiPost.mockRejectedValue(new ApiError(400, "PAYER_REFUSED", "x", { field: "first_name" }));
    const wrapper = await mountAt("/adherer/", MembershipPage);

    await walkToSummary(wrapper);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.get("[aria-current=step]").text()).toBe("Coordonnées");
    expect(wrapper.get("[role=alert]").text()).toContain("HelloAsso refuse ce prénom");
  });

  it("says why the member may not join, with no form", async () => {
    apiGet.mockResolvedValue({ ...OPEN, reasons: ["NO_BADGE"] });
    const wrapper = await mountAt("/adherer/", MembershipPage);

    expect(wrapper.text()).toContain(REASON_TEXT.NO_BADGE);
    expect(wrapper.find("form").exists()).toBe(false);
  });

  it("shows a refused checkout in French", async () => {
    apiGet.mockResolvedValue(OPEN);
    apiPost.mockRejectedValue(new ApiError(502, "PAYMENT_PROVIDER_ERROR", "HelloAsso answered 500"));
    const wrapper = await mountAt("/adherer/", MembershipPage);

    await walkToSummary(wrapper);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.get("[role=alert]").text()).toContain("HelloAsso ne répond pas");
  });

  it("thanks an active member", async () => {
    apiGet.mockResolvedValue({ ...OPEN, membership: MEMBERSHIP });
    const wrapper = await mountAt("/adherer/", MembershipPage);

    expect(wrapper.text()).toContain("Vous êtes adhérent·e cette saison.");
    expect(wrapper.text()).toContain("31 décembre 2027");
  });

  it("says when joining is closed", async () => {
    apiGet.mockResolvedValue({ ...OPEN, tier: null });
    const wrapper = await mountAt("/adherer/", MembershipPage);

    expect(wrapper.text()).toContain("Les adhésions ne sont pas ouvertes");
  });
});

describe("MembershipReturnPage", () => {
  afterEach(() => vi.resetAllMocks());

  it("has the API re-read the checkout", async () => {
    apiSend.mockResolvedValue(MEMBERSHIP);
    const wrapper = await mountAt("/adherer/merci/?checkoutIntentId=42&code=succeeded", MembershipReturnPage);

    expect(apiSend).toHaveBeenCalledWith("post", "/memberships/me/checkout/{intentId}/confirm/", { intentId: 42 });
    expect(wrapper.text()).toContain("Vous êtes adhérent·e cette saison.");
  });

  it("does not trust a refusal the API has not seen paid", async () => {
    apiSend.mockResolvedValue({ ...MEMBERSHIP, status: "pending" });
    const wrapper = await mountAt("/adherer/merci/?checkoutIntentId=42&code=refused", MembershipReturnPage);

    expect(wrapper.text()).toContain("Le paiement a été refusé.");
  });

  it("names no checkout", async () => {
    const wrapper = await mountAt("/adherer/merci/", MembershipReturnPage);

    expect(apiSend).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain("Ce paiement est introuvable.");
  });

  it("asks to wait when confirmed too often, not blaming HelloAsso", async () => {
    apiSend.mockRejectedValue(new ApiError(429, "RATE_LIMITED", "Too many requests.", { retry_after: 42 }));
    const wrapper = await mountAt("/adherer/merci/?checkoutIntentId=42&code=succeeded", MembershipReturnPage);

    expect(wrapper.get("[role=alert]").text()).toContain("Trop de vérifications d'un coup");
    expect(wrapper.text()).not.toContain("HelloAsso ne répond pas");
  });
});
