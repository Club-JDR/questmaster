import { mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, nextTick } from "vue";

import { useAutoRefresh, type AutoRefresh } from "./useAutoRefresh";

const refresh = vi.fn<() => Promise<boolean>>();
let held = false;
let ready = true;
let hidden = false;
let auto: AutoRefresh;
let wrapper: VueWrapper;
let periodic = true;

function mountIt() {
  wrapper = mount(
    defineComponent({
      setup() {
        auto = useAutoRefresh(refresh, {
          everyMs: 10_000,
          periodic: () => periodic,
          held: () => held,
          ready: () => ready,
        });
      },
      template: "<p />",
    }),
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  refresh.mockReset().mockResolvedValue(true);
  [held, ready, hidden] = [false, true, false];
  periodic = true;
  localStorage.clear();
  mountIt();
});
afterEach(() => {
  wrapper.unmount();
  vi.useRealTimers();
});

const pass = (seconds: number) => vi.advanceTimersByTimeAsync(seconds * 1_000);
function show(visible: boolean) {
  hidden = !visible;
  document.dispatchEvent(new Event("visibilitychange"));
  return pass(0);
}

describe("useAutoRefresh", () => {
  it("refreshes regularly, until unmounted", async () => {
    await pass(9);
    expect(refresh).not.toHaveBeenCalled();
    await pass(11);
    expect(refresh).toHaveBeenCalledTimes(2);
    wrapper.unmount();
    await pass(60);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("pauses in a hidden tab and refreshes when it is shown again", async () => {
    await show(false);
    await pass(60);
    expect(refresh).not.toHaveBeenCalled();
    await show(true);
    expect(refresh).toHaveBeenCalledOnce();
    await pass(10);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("stops and starts with the visitor's switch", async () => {
    auto.enabled.value = false;
    await nextTick();
    expect(auto.state.value).toBe("off");
    await pass(60);
    await show(false);
    await show(true);
    expect(refresh).not.toHaveBeenCalled();

    auto.enabled.value = true;
    await nextTick();
    await pass(0);
    expect(refresh).toHaveBeenCalledOnce();
    expect(auto.state.value).toBe("on");
  });

  it("stays off when stopped during a refresh", async () => {
    let finish: (ok: boolean) => void = () => {};
    refresh.mockImplementation(() => new Promise((resolve) => (finish = resolve)));
    await pass(10);
    auto.enabled.value = false;
    await nextTick();
    finish(true);
    await pass(60);
    expect(auto.state.value).toBe("off");
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("slows down while it fails, rejections included, then recovers", async () => {
    refresh.mockResolvedValueOnce(false).mockRejectedValueOnce(new Error("bug"));
    await pass(10);
    expect(auto.state.value).toBe("failing");
    await pass(19);
    expect(refresh).toHaveBeenCalledOnce();
    await pass(1);
    expect(refresh).toHaveBeenCalledTimes(2);
    await pass(39);
    expect(refresh).toHaveBeenCalledTimes(2);
    await pass(1);
    expect(refresh).toHaveBeenCalledTimes(3);
    expect(auto.state.value).toBe("on");
    await pass(10);
    expect(refresh).toHaveBeenCalledTimes(4);
  });

  it("waits while the visitor is on the data, then catches up at once", async () => {
    held = true;
    await pass(30);
    expect(refresh).not.toHaveBeenCalled();
    expect(auto.state.value).toBe("held");
    held = false;
    await pass(1);
    expect(refresh).toHaveBeenCalledOnce();
    expect(auto.state.value).toBe("on");
  });

  it("remembers that the visitor stopped it, on every page", async () => {
    auto.enabled.value = false;
    await nextTick();
    wrapper.unmount();
    mountIt();
    expect(auto.state.value).toBe("off");
    await pass(60);
    expect(refresh).not.toHaveBeenCalled();
  });

  it("may refresh only when going back to the tab, stopped or not", async () => {
    auto.enabled.value = false;
    await nextTick();
    wrapper.unmount();
    periodic = false;
    mountIt();
    await pass(60);
    expect(refresh).not.toHaveBeenCalled();
    await show(false);
    await show(true);
    expect(refresh).toHaveBeenCalledOnce();
    expect(auto.state.value).toBe("off");

    // Held then: caught up once released.
    await show(false);
    held = true;
    await show(true);
    expect(refresh).toHaveBeenCalledOnce();
    held = false;
    await pass(1);
    expect(refresh).toHaveBeenCalledTimes(2);
    await pass(60);
    expect(refresh).toHaveBeenCalledTimes(2);

    // Failed: tried again on its own, then quiet.
    refresh.mockResolvedValueOnce(false);
    await show(false);
    await show(true);
    expect(auto.state.value).toBe("failing");
    await pass(20);
    expect(auto.state.value).toBe("off");
    await pass(60);
    expect(refresh).toHaveBeenCalledTimes(4);
  });

  it("leaves a load of the page alone, and is not failing when replaced by it", async () => {
    ready = false;
    await pass(30);
    expect(refresh).not.toHaveBeenCalled();

    ready = true;
    refresh.mockImplementation(async () => {
      ready = false;
      return false;
    });
    await pass(10);
    expect(refresh).toHaveBeenCalledOnce();
    expect(auto.state.value).toBe("on");
  });

  it("refreshes at once when poked, after the refresh running", async () => {
    auto.poke();
    await pass(0);
    expect(refresh).toHaveBeenCalledOnce();

    let finish: (ok: boolean) => void = () => {};
    refresh.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)));
    auto.poke();
    auto.poke();
    auto.poke();
    finish(true);
    await pass(0);
    expect(refresh).toHaveBeenCalledTimes(3); // the running one, then one more
    await pass(9);
    expect(refresh).toHaveBeenCalledTimes(3);
  });

  it("ignores a poke while stopped, hidden or before its turn, never under the visitor's hands", async () => {
    auto.enabled.value = false;
    await nextTick();
    auto.poke();
    await pass(0);
    expect(refresh).not.toHaveBeenCalled();
    auto.enabled.value = true;
    await nextTick();
    await pass(0);
    refresh.mockClear();

    hidden = true;
    auto.poke();
    await pass(0);
    expect(refresh).not.toHaveBeenCalled();
    hidden = false;

    held = true;
    auto.poke();
    await pass(3);
    expect(refresh).not.toHaveBeenCalled();
    held = false;
    await pass(1);
    expect(refresh).toHaveBeenCalledOnce();
  });

  it("follows a period that changes", async () => {
    wrapper.unmount();
    let every = 10_000;
    wrapper = mount(
      defineComponent({
        setup() {
          auto = useAutoRefresh(refresh, { everyMs: () => every });
        },
        template: "<p />",
      }),
    );
    every = 60_000;
    auto.reschedule();
    await pass(59);
    expect(refresh).not.toHaveBeenCalled();
    await pass(1);
    expect(refresh).toHaveBeenCalledOnce();
  });
});
