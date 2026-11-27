import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import { defineComponent, type App } from "vue";
import { createMemoryHistory, createRouter, useRouter } from "vue-router";

import FlashMessages from "./components/FlashMessages.vue";
import { installErrorHandler, NEW_VERSION, UNEXPECTED_ERROR } from "./errorHandler";

const Page = defineComponent({
  components: { FlashMessages },
  setup() {
    const router = useRouter();
    return {
      fail: () => {
        throw new Error("boom");
      },
      reject: async () => {
        throw new Error("later");
      },
      leave: () => router.push("/gone/"),
      stale: () => {
        throw new TypeError("Failed to fetch dynamically imported module: http://x/assets/Fields-1a2b.js");
      },
    };
  },
  template: `<FlashMessages />
    <button id="throws" @click="fail">a</button>
    <button id="rejects" @click="reject">b</button>
    <button id="gone" @click="leave">c</button>
    <button id="stale" @click="stale">d</button>`,
});

let stop = () => {};
let logged: MockInstance;

async function mountPage(target: EventTarget = new EventTarget()) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/", component: { template: "<div />" } },
      { path: "/gone/", component: () => Promise.reject(new Error("chunk")) },
    ],
  });
  await router.push("/annonces/?open=on");
  const errors = {
    install: (app: App) => {
      stop = installErrorHandler(app, router, target);
    },
  };
  const wrapper = mount(Page, { global: { plugins: [router, errors] } });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  logged = vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => {
  stop();
  vi.restoreAllMocks();
});

describe("installErrorHandler", () => {
  it.each(["#throws", "#rejects"])("logs and tells an event handler's failure (%s)", async (button) => {
    const wrapper = await mountPage();
    await wrapper.get(button).trigger("click");
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe(UNEXPECTED_ERROR);
    expect(logged).toHaveBeenCalledWith(
      expect.stringContaining("/annonces/?open=on"),
      expect.any(Error),
    );
  });

  it("tells a promise nobody awaits, and the same message once", async () => {
    const target = new EventTarget();
    const wrapper = await mountPage(target);
    const raise = () => {
      const event = new Event("unhandledrejection", { cancelable: true });
      target.dispatchEvent(Object.assign(event, { reason: new Error("lost") }));
      return event;
    };

    expect(raise().defaultPrevented).toBe(true);
    raise();
    await flushPromises();

    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);
    expect(logged).toHaveBeenCalledTimes(2);
  });

  it("leaves a page that could not be loaded to its own message", async () => {
    const wrapper = await mountPage();
    await wrapper.get("#gone").trigger("click");
    await flushPromises();

    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(logged).not.toHaveBeenCalled();
  });

  it("offers to reload when a piece of code is gone, once", async () => {
    const warned = vi.spyOn(console, "warn").mockImplementation(() => {});
    const wrapper = await mountPage();
    await wrapper.get("#stale").trigger("click");
    await wrapper.get("#stale").trigger("click");
    await flushPromises();

    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);
    const alert = wrapper.get('[role="alert"]');
    expect(alert.text()).toContain(NEW_VERSION);
    const link = alert.get("a");
    expect(link.text()).toBe("Recharger la page");
    expect(link.attributes("href")).toBe("/annonces/?open=on");
    expect(logged).not.toHaveBeenCalled();
    expect(warned).toHaveBeenCalledWith(expect.stringContaining("/annonces/?open=on"), expect.any(TypeError));
  });
});
