import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiGet, resetSession } from "../api/client";
import { logout, onSessionEnd, resetSessionState, stopViewing, useSession, viewAs } from "./useSession";

/** The tabs' channel, delivered at once to every other instance. */
class FakeChannel extends EventTarget {
  static open = new Set<FakeChannel>();
  constructor(readonly name: string) {
    super();
    FakeChannel.open.add(this);
  }
  postMessage(data: unknown): void {
    for (const other of FakeChannel.open) {
      if (other !== this && other.name === this.name)
        other.dispatchEvent(new MessageEvent("message", { data }));
    }
  }
  close(): void {
    FakeChannel.open.delete(this);
  }
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let refreshAnswer: () => Response;
const ended = vi.fn();
let stop = () => {};

beforeEach(() => {
  FakeChannel.open.clear();
  vi.stubGlobal("BroadcastChannel", FakeChannel);
  // Expires at once: the next call refreshes.
  refreshAnswer = () => json(200, { access_token: "a1", expires_in: 1 });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh/")) return refreshAnswer();
      if (url.endsWith("/auth/logout/")) return new Response(null, { status: 204 });
      if (url.includes("/auth/view-as/")) return json(200, { access_token: "a2", expires_in: 900 });
      return json(200, { id: "5" });
    }),
  );
  resetSession();
  resetSessionState();
  ended.mockReset();
  stop = onSessionEnd(ended);
});
afterEach(() => {
  stop();
  vi.unstubAllGlobals();
});

async function logIn() {
  const { session, ready } = useSession();
  await ready;
  expect(session.status).toBe("authenticated");
  return session;
}

describe("session end", () => {
  it.each(["INVALID_REFRESH_TOKEN", "REFRESH_TOKEN_REUSED", "NOT_A_PLAYER", "NOT_AN_ADMIN"])(
    "resets the session when the API refuses to renew it (%s)",
    async (code) => {
      const session = await logIn();
      refreshAnswer = () => json(403, { code });
      await Promise.all([apiGet("/special-events/"), apiGet("/leaderboards/")]);

      expect(session.status).toBe("anonymous");
      expect(session.user).toBeNull();
      expect(ended).toHaveBeenCalledExactlyOnceWith("lost");
    },
  );

  it.each([
    [503, { code: "DISCORD_API_ERROR" }],
    [403, { code: "BAD_ORIGIN" }],
    [502, "proxy"],
  ])("keeps the session through an outage (%i)", async (status, body) => {
    const session = await logIn();
    refreshAnswer = () => json(status, body);
    await apiGet("/special-events/");
    expect(session.status).toBe("authenticated");
    expect(ended).not.toHaveBeenCalled();

    // Refused once the API answers again: the session was not forgotten meanwhile.
    refreshAnswer = () => json(403, { code: "INVALID_REFRESH_TOKEN" });
    await apiGet("/special-events/");
    expect(ended).toHaveBeenCalledExactlyOnceWith("lost");
  });

  it("is not an end for a visitor who never logged in", async () => {
    refreshAnswer = () => json(403, { code: "INVALID_REFRESH_TOKEN" });
    const { session, ready } = useSession();
    await ready;
    await apiGet("/special-events/");
    expect(session.status).toBe("anonymous");
    expect(ended).not.toHaveBeenCalled();
  });

  it("is told by another tab's logout, once", async () => {
    const other = new FakeChannel("qm-session");
    const session = await logIn();
    other.postMessage("something else");
    expect(session.status).toBe("authenticated");

    other.postMessage("logout");
    expect(session.status).toBe("anonymous");
    other.postMessage("logout");
    expect(ended).toHaveBeenCalledExactlyOnceWith("logout");
  });

  it.each([
    ["started", () => viewAs("5")],
    ["stopped", () => stopViewing()],
  ])("is told to the other tabs when a view-as is %s", async (_name, swap) => {
    await logIn();
    const heard = vi.fn();
    const other = new FakeChannel("qm-session");
    other.addEventListener("message", (event) => heard((event as MessageEvent).data));
    vi.stubGlobal("location", { assign: vi.fn() });
    await swap();
    expect(heard).toHaveBeenCalledExactlyOnceWith("swap");
    expect(ended).not.toHaveBeenCalled();

    other.postMessage("swap");
    expect(ended).toHaveBeenCalledExactlyOnceWith("swap");
  });

  it("is told to the other tabs, not to the tab logging out", async () => {
    await logIn();
    const heard = vi.fn();
    const other = new FakeChannel("qm-session");
    other.addEventListener("message", (event) => heard((event as MessageEvent).data));
    const assign = vi.fn();
    vi.stubGlobal("location", { assign });

    // A request renewing the token while the logout is on its way is no session loss.
    refreshAnswer = () => json(403, { code: "INVALID_REFRESH_TOKEN" });
    await Promise.all([logout(), apiGet("/special-events/")]);
    await flushPromises();

    expect(heard).toHaveBeenCalledExactlyOnceWith("logout");
    expect(assign).toHaveBeenCalledWith("/annonces/");
    expect(ended).not.toHaveBeenCalled();
  });
});
