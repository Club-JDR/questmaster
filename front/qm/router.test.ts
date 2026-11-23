import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RouteLocationNormalized } from "vue-router";

import { requireLogin } from "./router";

const session = { status: "anonymous" as "anonymous" | "authenticated", user: null };

vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const to = (requiresAuth?: boolean) =>
  ({ meta: { requiresAuth }, fullPath: "/badges/?user_id=1" }) as unknown as RouteLocationNormalized;

beforeEach(() => {
  session.status = "anonymous";
});

describe("requireLogin", () => {
  it("lets anyone into a public page", async () => {
    const redirect = vi.fn();
    expect(await requireLogin(to(), redirect)).toBe(true);
    expect(redirect).not.toHaveBeenCalled();
  });

  it("sends an anonymous visitor of a members' page to the login", async () => {
    const redirect = vi.fn();
    expect(await requireLogin(to(true), redirect)).toBe(false);
    expect(redirect).toHaveBeenCalledWith("/login/?next=/badges/?user_id=1");
  });

  it("lets a member in", async () => {
    session.status = "authenticated";
    expect(await requireLogin(to(true), vi.fn())).toBe(true);
  });
});
