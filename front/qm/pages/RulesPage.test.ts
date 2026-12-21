import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import { resetAcceptedRules } from "../rules";
import RulesPage from "./RulesPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
const session = reactive({ status: "anonymous", user: null as Record<string, unknown> | null });
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));
afterEach(() => {
  session.user = null;
  apiSend.mockReset();
  resetAcceptedRules();
});

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: "/reglement/",
        component: RulesPage,
        meta: { rulesDocument: "general" },
      },
      {
        path: "/reglement/mj/",
        component: RulesPage,
        meta: { rulesDocument: "gm" },
      },
    ],
  });
  await router.push(url);
  const wrapper = mount(RulesPage, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  apiGet
    .mockReset()
    .mockImplementation(async (_path: string, params: { document: string }) => {
      if (params.document === "gm")
        throw new ApiError(404, "NOT_FOUND", "nope");
      return {
        document: "general",
        name: "Règlement du Club JDR",
        number: 3,
        published_at: "2026-12-21T10:00:00+00:00",
        articles: [
          {
            id: 7,
            anchor: "article-1",
            label: "Article 1",
            emoji: "📨",
            title: "Contact",
            body_html: "<p>Tout.</p>",
            breaches: [
              {
                id: "b1",
                label: "Débat houleux",
                steps: [
                  { level: "reminder", name: "Rappel à l'ordre" },
                  { level: "warning", name: "Avertissement" },
                  { level: "ban", name: "Ban" },
                ],
              },
              { id: "b2", label: "Spam", steps: [{ level: "ban", name: "Ban" }] },
            ],
          },
          {
            id: 8,
            anchor: "article-2",
            label: "Article 2",
            emoji: "",
            title: "Gratuité",
            body_html: "<p>Gratuit.</p>",
            breaches: [],
          },
        ],
      };
    });
});

it("shows the version in force, its contents and each article", async () => {
  const wrapper = await mountAt("/reglement/");
  expect(apiGet).toHaveBeenCalledWith("/rules/{document}/", {
    document: "general",
  });
  expect(wrapper.get("h1").text()).toBe("Règlement du Club JDR");
  expect(wrapper.text()).toContain(
    "Version 3, en vigueur depuis le 21 décembre 2026",
  );
  expect(wrapper.get('a[href="#article-1"]').text()).toBe(
    "📨 Article 1 – Contact",
  );
  const contact = wrapper.get("#article-1");
  expect(contact.get("h2").text()).toBe("📨 Article 1 – Contact");
  expect(contact.text()).not.toContain("En bref"); // the summary is Discord's
  expect(wrapper.get('a[href="/reglement/mj/"]').text()).toBe(
    "Règlement des MJ",
  );
  // The public site's page is the reference.
  expect(document.head.querySelector('link[rel="canonical"]')?.getAttribute("href")).toBe(
    "https://club-jdr.fr/reglement/",
  );
  wrapper.unmount();
  expect(document.head.querySelector('link[rel="canonical"]')).toBeNull();
});

it("folds each article's sanctions under it, their gravity in colour", async () => {
  const wrapper = await mountAt("/reglement/");
  expect(wrapper.text()).not.toContain("Ordre de gravité");
  const table = wrapper.get("#article-1 details");
  expect(table.get("summary").text()).toContain("Sanctions (2 manquements)");
  expect(table.findAll("thead th").map((th) => th.text())).toEqual(["Manquement", "1re fois", "2e fois", "3e fois"]);
  const [debate, spam] = table.findAll("tbody tr");
  expect(debate!.findAll("td").map((td) => td.text())).toEqual(["Rappel à l'ordre", "Avertissement", "Ban"]);
  expect(debate!.findAll("td")[1]!.classes()).toContain("text-warning-accent");
  expect(debate!.findAll("td")[2]!.classes()).toContain("text-error-accent");
  expect(spam!.findAll("td").map((td) => td.text())).toEqual(["Ban", "", ""]);
  expect(wrapper.find("#article-2 details").exists()).toBe(false);
});

it("says when the rules are not published yet", async () => {
  const wrapper = await mountAt("/reglement/mj/");
  expect(wrapper.get("h1").text()).toBe("Règlement des MJ");
  expect(wrapper.text()).toContain("Ce règlement n'est pas encore publié");
});

it("lets a member accept the rules, and says once they have", async () => {
  const anonymous = await mountAt("/reglement/");
  expect(anonymous.text()).not.toContain("accepté");
  anonymous.unmount();

  session.user = { id: "7", is_gm: false, rules_to_accept: ["general", "gm"] };
  apiSend.mockResolvedValue({ document: "general", number: 3, already: false });
  const wrapper = await mountAt("/reglement/");
  expect(wrapper.text()).toContain("Vous n'avez pas encore accepté ce règlement.");
  await wrapper.findAll("button").find((b) => b.text() === "J'accepte ce règlement")!.trigger("click");
  await flushPromises();

  expect(apiSend).toHaveBeenCalledWith("post", "/rules/{document}/acceptance/", { document: "general" });
  expect(wrapper.get('[role="status"]').text()).toBe("C'est noté : vous acceptez ce règlement.");
});
