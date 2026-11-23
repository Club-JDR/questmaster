import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import UnsavedDialog from "./components/UnsavedDialog.vue";
import { keepUnsaved } from "./router";
import { mayLeave, useUnsavedGuard } from "./unsaved";

const values = reactive<{ text: string; size: number | string }>({ text: "", size: 3 });
let saved = () => {};

const FormPage = defineComponent({
  setup() {
    ({ saved } = useUnsavedGuard(() => values));
  },
  template: "<form />",
});
const App = defineComponent({
  components: { UnsavedDialog },
  template: "<RouterView /><UnsavedDialog />",
});

let wrapper: VueWrapper;

async function open() {
  Object.assign(values, { text: "un\r\ndeux", size: 3 });
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/form/", component: FormPage },
      { path: "/list/", component: { template: "<p />" } },
    ],
  });
  router.beforeEach(keepUnsaved);
  await router.push("/form/");
  wrapper = mount(App, { global: { plugins: [router] } });
  await flushPromises();
  return router;
}

/** Go to the list; what the visitor is asked, if anything. */
async function leave(router: Awaited<ReturnType<typeof open>>) {
  void router.push("/list/");
  await flushPromises();
  return wrapper.get("dialog").attributes("open") !== undefined;
}

async function choose(label: string) {
  await wrapper
    .findAll("dialog button")
    .find((button) => button.text() === label)!
    .trigger("click");
  await flushPromises();
}

const unloadStopped = () => {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
};

afterEach(() => wrapper.unmount());

describe("useUnsavedGuard", () => {
  it("lets an untouched form go, line endings and number inputs aside", async () => {
    const router = await open();
    Object.assign(values, { text: "un\ndeux", size: "3" });
    expect(unloadStopped()).toBe(false);
    expect(await leave(router)).toBe(false);
    expect(router.currentRoute.value.path).toBe("/list/");
  });

  it("asks before losing what was typed, and stays", async () => {
    const router = await open();
    values.text = "trois";
    expect(unloadStopped()).toBe(true);
    expect(await leave(router)).toBe(true);

    await choose("Rester sur la page");
    expect(router.currentRoute.value.path).toBe("/form/");
    expect(await leave(router)).toBe(true); // asked again
  });

  it("stays when the dialog is closed (Escape)", async () => {
    const router = await open();
    values.text = "trois";
    await leave(router);
    await wrapper.get("dialog").trigger("close");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/form/");
  });

  it("leaves when accepted, and forgets the form", async () => {
    const router = await open();
    values.text = "trois";
    await leave(router);
    await choose("Quitter sans enregistrer");
    expect(router.currentRoute.value.path).toBe("/list/");
    values.text = "quatre";
    expect(unloadStopped()).toBe(false);
    expect(await mayLeave()).toBe(true);
  });

  it("does not ask once saved, nor for a change of query", async () => {
    const router = await open();
    values.text = "trois";
    await router.push("/form/?page=2");
    expect(router.currentRoute.value.fullPath).toBe("/form/?page=2");
    saved();
    expect(await leave(router)).toBe(false);
    expect(router.currentRoute.value.path).toBe("/list/");
  });

  it("asks before a full load the app starts, and the browser does not ask again", async () => {
    await open();
    values.text = "trois";
    const answer = mayLeave();
    await flushPromises();
    await choose("Quitter sans enregistrer");
    expect(await answer).toBe(true);
    expect(unloadStopped()).toBe(false);
  });
});
