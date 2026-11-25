import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { loadCached, readCache } from "@shared/resourceCache";

import { onFlashNow } from "./flash";
import { installSessionEnd, SESSION_LOST } from "./sessionEnd";

let end: (reason: "lost" | "logout" | "swap") => void = () => {};
vi.mock("@shared/composables/useSession", () => ({
  AFTER_SWAP: "/",
  loginUrl: (next: string) => `/login/?next=${next}`,
  onSessionEnd: (listener: typeof end) => {
    end = listener;
    return () => {};
  },
}));

const leave = { to: vi.fn(), reload: vi.fn() };
const flashed = vi.fn();
let stopFlash = () => {};

async function visit(url: string): Promise<void> {
  const component = { template: "<div />" };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/", component },
      { path: "/badges/", component, meta: { requiresAuth: true } },
    ],
  });
  await router.push(url);
  installSessionEnd(router, leave);
}

beforeEach(() => {
  vi.clearAllMocks();
  stopFlash = onFlashNow(flashed);
});
afterEach(() => stopFlash());

describe("installSessionEnd", () => {
  it.each(["lost", "logout"] as const)("sends a members' page to the login (%s)", async (reason) => {
    await visit("/badges/?user_id=1");
    end(reason);
    expect(leave.to).toHaveBeenCalledExactlyOnceWith("/login/?next=/badges/?user_id=1");
    expect(flashed).not.toHaveBeenCalled();
  });

  it.each(["/badges/", "/annonces/"])("starts over after a view-as in another tab (%s)", async (url) => {
    await visit(url);
    end("swap");
    expect(leave.to).toHaveBeenCalledExactlyOnceWith("/");
    expect(leave.reload).not.toHaveBeenCalled();
  });

  it("keeps a public page and says the session is over", async () => {
    await visit("/annonces/");
    await loadCached("k", async () => "the member's");
    end("lost");
    expect(readCache("k")).toBeNull();
    expect(leave.to).not.toHaveBeenCalled();
    expect(leave.reload).not.toHaveBeenCalled();
    expect(flashed).toHaveBeenCalledWith({ category: "warning", message: SESSION_LOST });
  });

  it("reloads a public page logged out from another tab", async () => {
    await visit("/annonces/");
    localStorage.setItem("qm_game_draft:1:new:", "{}");
    end("logout");
    expect(localStorage.getItem("qm_game_draft:1:new:")).toBeNull();
    expect(leave.reload).toHaveBeenCalledOnce();
    expect(flashed).not.toHaveBeenCalled();
  });
});
