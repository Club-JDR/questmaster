import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import RulesPage from "./RulesPage.vue";

const apiGet = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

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
          },
          {
            id: 8,
            anchor: "article-2",
            label: "Article 2",
            emoji: "",
            title: "Gratuité",
            body_html: "<p>Gratuit.</p>",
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

it("says when the rules are not published yet", async () => {
  const wrapper = await mountAt("/reglement/mj/");
  expect(wrapper.get("h1").text()).toBe("Règlement des MJ");
  expect(wrapper.text()).toContain("Ce règlement n'est pas encore publié");
});
