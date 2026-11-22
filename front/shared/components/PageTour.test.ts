import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { resetHints } from "../composables/useHints";
import PageTour from "./PageTour.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as "anonymous" | "authenticated",
});

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("../composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const STEPS = [{ title: "Bienvenue", text: "Un message sans cible." }];
const BANNER = "Première visite ?";

async function mountPage(path = "/", props: Record<string, unknown> = {}) {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: defineComponent({ template: "<div />" }) }],
  });
  await router.push(path);
  const wrapper = mount(PageTour, {
    props: {
      hint: "first_visit",
      title: BANNER,
      text: "Un tour rapide.",
      steps: STEPS,
      ...props,
    },
    attachTo: document.body,
    global: { plugins: [router] },
  });
  await flushPromises();
  return { wrapper, router };
}

function buttonNamed(wrapper: Awaited<ReturnType<typeof mountPage>>["wrapper"], label: string) {
  return wrapper.findAll("button").find((candidate) => candidate.text().includes(label));
}

beforeEach(() => {
  resetHints();
  apiGet.mockReset();
  apiSend.mockReset();
  apiGet.mockResolvedValue({ seen: [] });
  apiSend.mockResolvedValue({ seen: ["first_visit"] });
  session.status = "authenticated";
});

afterEach(() => {
  document.body.innerHTML = "";
});

describe("PageTour", () => {
  it("offers the tour in a banner to a member who has not answered it", async () => {
    const { wrapper } = await mountPage();
    expect(wrapper.text()).toContain(BANNER);
    expect(buttonNamed(wrapper, "Faire la visite")).toBeDefined();
    expect(buttonNamed(wrapper, "Visite guidée")).toBeUndefined();
    wrapper.unmount();
  });

  it("only offers the replay button once the member has answered", async () => {
    apiGet.mockResolvedValue({ seen: ["first_visit"] });
    const { wrapper } = await mountPage();
    expect(wrapper.text()).not.toContain(BANNER);
    expect(buttonNamed(wrapper, "Visite guidée")).toBeDefined();
    wrapper.unmount();
  });

  it("gives an anonymous visitor the replay button, and asks nothing of the API", async () => {
    session.status = "anonymous";
    const { wrapper } = await mountPage();
    expect(apiGet).not.toHaveBeenCalled();
    expect(wrapper.text()).not.toContain(BANNER);
    expect(buttonNamed(wrapper, "Visite guidée")).toBeDefined();
    wrapper.unmount();
  });

  it("'Non merci' records the answer and leaves the replay button", async () => {
    const { wrapper } = await mountPage();
    await buttonNamed(wrapper, "Non merci")!.trigger("click");
    await flushPromises();
    expect(wrapper.text()).not.toContain(BANNER);
    expect(buttonNamed(wrapper, "Visite guidée")).toBeDefined();
    expect(apiSend).toHaveBeenCalledWith("post", "/users/me/hints/{hint}/", {
      hint: "first_visit",
    });
    wrapper.unmount();
  });

  it("'Faire la visite' starts the tour and records the answer once", async () => {
    const { wrapper } = await mountPage();
    await buttonNamed(wrapper, "Faire la visite")!.trigger("click");
    await flushPromises();
    expect(wrapper.find('[role="dialog"]').text()).toContain("Bienvenue");
    expect(apiSend).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("starts from ?visite=1, then drops the parameter", async () => {
    apiGet.mockResolvedValue({ seen: ["first_visit"] });
    const { wrapper, router } = await mountPage("/?visite=1&period=year");
    expect(wrapper.find('[role="dialog"]').exists()).toBe(true);
    expect(router.currentRoute.value.query).toEqual({ period: "year" });
    wrapper.unmount();
  });

  it("holds a ?visite=1 start until the page is ready", async () => {
    const { wrapper } = await mountPage("/?visite=1", { ready: false });
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false);
    await wrapper.setProps({ ready: true });
    await flushPromises();
    expect(wrapper.find('[role="dialog"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it("shows nothing but the button when the hints cannot be loaded", async () => {
    apiGet.mockRejectedValue(new Error("network"));
    const { wrapper } = await mountPage();
    expect(wrapper.text()).not.toContain(BANNER);
    expect(buttonNamed(wrapper, "Visite guidée")).toBeDefined();
    wrapper.unmount();
  });
});
