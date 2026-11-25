import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiGet, apiLogout, apiPost, refresh, resetSession, startViewAs, stopViewAs } from "./client";
import { loadCached, readCache } from "../resourceCache";

type Handler = (url: string, init: RequestInit) => Response;

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const token = (value: string, expires_in = 900) => json(200, { access_token: value, expires_in });

let calls: { url: string; init: RequestInit }[];

function mockFetch(handler: Handler): void {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      calls.push({ url, init });
      return handler(url, init);
    }),
  );
}

const authHeader = (index: number) =>
  (calls[index]?.init.headers as Record<string, string> | undefined)?.Authorization;

beforeEach(() => resetSession());
afterEach(() => vi.unstubAllGlobals());

describe("refresh", () => {
  it("gets an access token from the refresh cookie", async () => {
    mockFetch(() => token("a1"));
    expect(await refresh()).toBe(true);
    expect(calls[0]).toMatchObject({
      url: "/api/v1/auth/refresh/",
      init: { method: "POST", credentials: "same-origin" },
    });
  });

  it("shares one request between concurrent callers (single-use refresh token)", async () => {
    mockFetch(() => token("a1"));
    await Promise.all([refresh(), refresh(), refresh()]);
    expect(calls).toHaveLength(1);
  });

  it("retries once when the network drops the answer", async () => {
    let first = true;
    mockFetch(() => {
      if (first) {
        first = false;
        throw new TypeError("network");
      }
      return token("a2");
    });
    expect(await refresh()).toBe(true);
    expect(calls).toHaveLength(2);
  });

  it("gives up after one retry", async () => {
    mockFetch(() => {
      throw new TypeError("offline");
    });
    await expect(refresh()).rejects.toThrow("offline");
    expect(calls).toHaveLength(2);
  });

  it("reports no session otherwise", async () => {
    mockFetch(() => json(403, { error: "no", code: "INVALID_REFRESH_TOKEN" }));
    expect(await refresh()).toBe(false);
  });
});

describe("apiGet", () => {
  it("sends the bearer token and never the cookies", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(200, { ok: 1 })));
    await apiGet("/leaderboards/");
    expect(calls[1]?.url).toBe("/api/v1/leaderboards/");
    expect(authHeader(1)).toBe("Bearer a1");
    expect(calls[1]?.init.credentials).toBe("omit");
  });

  it("reuses a fresh token without refreshing again", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(200, {})));
    await apiGet("/leaderboards/");
    await apiGet("/leaderboards/");
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh/"))).toHaveLength(1);
  });

  it("renews a token about to expire before using it", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("short", 10) : json(200, {})));
    await apiGet("/leaderboards/");
    await apiGet("/leaderboards/");
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh/"))).toHaveLength(2);
  });

  it("goes anonymous without a session", async () => {
    mockFetch((url) =>
      url.endsWith("/auth/refresh/") ? json(403, { code: "INVALID_REFRESH_TOKEN" }) : json(200, []),
    );
    await apiGet("/special-events/");
    expect(authHeader(1)).toBeUndefined();
  });

  it("asks for a session once per page load when there is none", async () => {
    mockFetch((url) =>
      url.endsWith("/auth/refresh/") ? json(403, { code: "INVALID_REFRESH_TOKEN" }) : json(200, []),
    );
    await apiGet("/special-events/");
    await apiGet("/special-events/");
    expect(await refresh()).toBe(false);
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh/"))).toHaveLength(1);
  });

  it("asks again after an outage or a rate limit, which tell nothing of the session", async () => {
    let refreshes = 0;
    mockFetch((url) => {
      if (!url.endsWith("/auth/refresh/")) return json(200, []);
      refreshes += 1;
      if (refreshes === 1) return json(502, {});
      return refreshes === 2 ? json(429, { code: "RATE_LIMITED" }) : token("a1");
    });
    await apiGet("/special-events/");
    await apiGet("/special-events/");
    await apiGet("/special-events/");
    expect(authHeader(calls.length - 1)).toBe("Bearer a1");
  });

  it("refreshes once and retries when the token is refused", async () => {
    let refreshes = 0;
    let gets = 0;
    mockFetch((url) => {
      if (url.endsWith("/auth/refresh/")) return token(`a${++refreshes}`);
      return ++gets === 1 ? json(403, { code: "UNAUTHORIZED" }) : json(200, { ok: 1 });
    });
    expect(await apiGet("/leaderboards/")).toEqual({ ok: 1 });
    expect(authHeader(calls.length - 1)).toBe("Bearer a2");
  });

  it("fills path parameters and raises ApiError with the API's code", async () => {
    mockFetch((url) =>
      url.endsWith("/auth/refresh/")
        ? token("a1")
        : json(404, { error: "Special event not found", code: "NOT_FOUND" }),
    );
    const error = await apiGet("/special-events/{id}/leaderboard/", { id: 42 }).catch((e) => e);
    expect(calls[1]?.url).toBe("/api/v1/special-events/42/leaderboard/");
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "NOT_FOUND" });
  });
});

describe("apiGet query string", () => {
  it("appends the defined query values", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(200, [])));
    await apiGet("/users/search/", {}, { q: "ali ce", page: undefined });
    expect(calls[1]?.url).toBe("/api/v1/users/search/?q=ali+ce");
  });

  it("repeats the key of an array value", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(200, {})));
    await apiGet("/games/", {}, { status: ["open", "closed"], page: 2 });
    expect(calls[1]?.url).toBe("/api/v1/games/?status=open&status=closed&page=2");
  });
});

describe("apiPost", () => {
  it("sends the JSON body with the bearer token", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(200, { added: true })));
    const answer = await apiPost("/systems/{id}/interests/", { id: 3 }, { role: "player" });
    expect(answer).toEqual({ added: true });
    expect(calls[1]).toMatchObject({
      url: "/api/v1/systems/3/interests/",
      init: { method: "POST", body: '{"role":"player"}', credentials: "omit" },
    });
    expect(authHeader(1)).toBe("Bearer a1");
    const headers = calls[1]?.init.headers as Record<string, string>;
    expect(headers["Content-Type"]).toBe("application/json");
  });

  it.each([200, 500])("forgets what pages loaded, applied or not (%i)", async (status) => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? token("a1") : json(status, {})));
    await loadCached("k", async () => 1);
    await apiGet("/systems/").catch(() => null);
    expect(readCache("k")).not.toBeNull();
    await apiPost("/systems/{id}/interests/", { id: 3 }, { role: "gm" }).catch(() => null);
    expect(readCache("k")).toBeNull();
  });

  it("raises ApiError when the write is refused", async () => {
    mockFetch((url) =>
      url.endsWith("/auth/refresh/")
        ? json(403, { code: "INVALID_REFRESH_TOKEN" })
        : json(403, { error: "GM access required.", code: "UNAUTHORIZED" }),
    );
    const error = await apiPost("/systems/{id}/interests/", { id: 3 }, { role: "gm" }).catch(
      (e) => e,
    );
    expect(error).toMatchObject({ status: 403, code: "UNAUTHORIZED" });
  });
});

describe("view-as", () => {
  it("starts with the admin's token and cookie, then uses the member's token", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/refresh/")) return token("admin");
      if (url.includes("/auth/view-as/")) return token("member");
      return json(200, {});
    });
    await startViewAs("123456789012345678");
    expect(calls[1]).toMatchObject({
      url: "/api/v1/auth/view-as/123456789012345678/",
      init: { method: "POST", credentials: "same-origin" },
    });
    expect(authHeader(1)).toBe("Bearer admin");

    await apiGet("/users/me/");
    expect(authHeader(2)).toBe("Bearer member");
  });

  it("stops with the cookie alone, and raises the refusal", async () => {
    mockFetch(() => json(403, { code: "INVALID_REFRESH_TOKEN" }));
    const error = await stopViewAs().catch((e) => e);
    expect(calls[0]?.url).toBe("/api/v1/auth/view-as/stop/");
    expect(authHeader(0)).toBeUndefined();
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("INVALID_REFRESH_TOKEN");
  });
});

describe("apiLogout", () => {
  it("closes the API session and forgets the token, even when offline", async () => {
    mockFetch(() => {
      throw new TypeError("offline");
    });
    await expect(apiLogout()).resolves.toBeUndefined();
    expect(calls[0]).toMatchObject({ url: "/api/v1/auth/logout/", init: { method: "POST" } });
  });
});
