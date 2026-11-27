import { mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, nextTick, ref } from "vue";

import { liveUrl, useLiveUpdates, type LiveTopic, type LiveUpdates } from "./useLiveUpdates";

/** Just enough of EventSource: the test opens, cuts and refuses the streams. */
class FakeEventSource {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 2;
  static all: FakeEventSource[] = [];
  readyState = FakeEventSource.CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    FakeEventSource.all.push(this);
  }
  close(): void {
    this.readyState = FakeEventSource.CLOSED;
  }
  accept(): void {
    this.readyState = FakeEventSource.OPEN;
    this.onopen?.();
  }
  signal(): void {
    this.onmessage?.(new MessageEvent("message", { data: '{"game": 3, "rev": 1}' }));
  }
  /** Cut: the browser tries again by itself. */
  cut(): void {
    this.readyState = FakeEventSource.CONNECTING;
    this.onerror?.();
  }
  /** Refused (503, 502): closed for good. */
  refuse(): void {
    this.readyState = FakeEventSource.CLOSED;
    this.onerror?.();
  }
}

const refresh = vi.fn<() => Promise<boolean>>();
const topic = ref<LiveTopic | null>({ game: 3 });
let hidden = false;
let live: LiveUpdates;
let wrapper: VueWrapper;

function streams(): FakeEventSource[] {
  return FakeEventSource.all.filter((stream) => stream.readyState !== FakeEventSource.CLOSED);
}
function current(): FakeEventSource {
  const [stream, ...others] = streams();
  if (!stream || others.length) throw new Error(`${streams().length} streams open`);
  return stream;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  FakeEventSource.all = [];
  refresh.mockReset().mockResolvedValue(true);
  topic.value = { game: 3 };
  hidden = false;
  localStorage.clear();
  wrapper = mount(
    defineComponent({
      setup() {
        live = useLiveUpdates(refresh, { topic: () => topic.value, everyMs: 10_000 });
      },
      template: "<p />",
    }),
  );
});
afterEach(() => {
  wrapper.unmount();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const pass = (seconds: number) => vi.advanceTimersByTimeAsync(seconds * 1_000);
function show(visible: boolean) {
  hidden = !visible;
  document.dispatchEvent(new Event("visibilitychange"));
  return pass(0);
}

describe("liveUrl", () => {
  it("names a game or the list", () => {
    expect(liveUrl({ game: 12 })).toBe("/api/v1/events/?game=12");
    expect(liveUrl({ list: "games" })).toBe("/api/v1/events/?list=games");
  });
});

describe("useLiveUpdates", () => {
  it("refreshes on each signal, and polls only as a safety net while live", async () => {
    current().accept();
    expect(live.live.value).toBe(true);
    await pass(60);
    expect(refresh).not.toHaveBeenCalled(); // the first opening follows the page's load

    current().signal();
    await pass(0);
    expect(refresh).toHaveBeenCalledOnce();
    await pass(299);
    expect(refresh).toHaveBeenCalledOnce();
    await pass(1);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("polls as before while the stream is out of reach, then tries it again", async () => {
    current().refuse();
    expect(live.live.value).toBe(false);
    await pass(10);
    expect(refresh).toHaveBeenCalledOnce();

    await pass(45); // reopened between 15 and 45 s
    current().accept();
    await pass(0);
    // Back: once at once, what changed meanwhile was not said.
    expect(refresh.mock.calls.length).toBeGreaterThanOrEqual(2);
    const before = refresh.mock.calls.length;
    await pass(60);
    expect(refresh).toHaveBeenCalledTimes(before);
  });

  it("refreshes once when the browser reconnects a cut stream", async () => {
    const stream = current();
    stream.accept();
    stream.cut();
    expect(live.live.value).toBe(false);
    stream.accept();
    await pass(0);
    expect(refresh).toHaveBeenCalledOnce();
    expect(FakeEventSource.all).toHaveLength(1);
  });

  it("holds no stream in a hidden tab nor while stopped", async () => {
    current().accept();
    await show(false);
    expect(streams()).toEqual([]);
    await show(true);
    current().accept();
    await pass(0);
    expect(refresh).toHaveBeenCalledOnce(); // the tab's return, not twice

    live.enabled.value = false;
    await nextTick();
    expect(streams()).toEqual([]);
    expect(live.live.value).toBe(false);
    live.enabled.value = true;
    await nextTick();
    current().accept();
    await pass(0);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("follows the topic, and nothing before there is one", async () => {
    topic.value = null;
    await nextTick();
    expect(streams()).toEqual([]);
    topic.value = { list: "games" };
    await nextTick();
    expect(current().url).toBe("/api/v1/events/?list=games");
  });

  it("closes the stream when the page goes", () => {
    current().accept();
    wrapper.unmount();
    expect(streams()).toEqual([]);
    wrapper = mount({ template: "<p />" });
  });

  it("polls only without EventSource", async () => {
    wrapper.unmount();
    vi.stubGlobal("EventSource", undefined);
    wrapper = mount(
      defineComponent({
        setup() {
          live = useLiveUpdates(refresh, { topic: () => topic.value, everyMs: 10_000 });
        },
        template: "<p />",
      }),
    );
    await pass(10);
    expect(refresh).toHaveBeenCalledOnce();
    expect(live.live.value).toBe(false);
  });
});
