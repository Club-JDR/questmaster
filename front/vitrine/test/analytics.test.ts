import { afterEach, describe, expect, it } from "vitest";

import {
  GA_COOKIE_EXPIRES,
  GTAG_URL,
  cookieDomains,
  disableAnalytics,
  enableAnalytics,
  parseConsent,
} from "../app/utils/analytics";

type TestWindow = Window & { dataLayer?: IArguments[]; gtag?: unknown };

function calls(): unknown[][] {
  return ((window as TestWindow).dataLayer ?? []).map((args) => Array.from(args));
}

afterEach(() => {
  delete (window as TestWindow).dataLayer;
  delete (window as TestWindow).gtag;
  document.head.innerHTML = "";
  for (const pair of document.cookie.split(";")) {
    const name = pair.split("=")[0]!.trim();
    if (name) document.cookie = `${name}=; Max-Age=0; path=/`;
  }
});

describe("consent cookie", () => {
  it("knows only the two answers", () => {
    expect(parseConsent("accepte")).toBe("accepte");
    expect(parseConsent("refuse")).toBe("refuse");
    expect(parseConsent("oui")).toBeNull();
    expect(parseConsent(undefined)).toBeNull();
  });
});

describe("enabling analytics", () => {
  it("denies every purpose by default, grants analytics only, then loads the tag", () => {
    enableAnalytics(window, "G-TEST");

    const [defaults, update, , config] = calls();
    expect(defaults).toEqual([
      "consent",
      "default",
      {
        analytics_storage: "denied",
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied",
      },
    ]);
    expect(update).toEqual(["consent", "update", { analytics_storage: "granted" }]);
    expect(config).toEqual(["config", "G-TEST", { cookie_expires: GA_COOKIE_EXPIRES }]);
    const scripts = document.head.querySelectorAll("script");
    expect(scripts).toHaveLength(1);
    expect(scripts[0]!.src).toBe(`${GTAG_URL}?id=G-TEST`);
  });

  it("keeps GA cookies 13 months at most", () => {
    expect(GA_COOKIE_EXPIRES).toBeLessThanOrEqual(60 * 60 * 24 * 396);
  });

  it("loads the tag once, granting again after a withdrawal", () => {
    enableAnalytics(window, "G-TEST");
    disableAnalytics(window);
    enableAnalytics(window, "G-TEST");

    expect(document.head.querySelectorAll("script")).toHaveLength(1);
    expect(calls().slice(-2)).toEqual([
      ["consent", "update", { analytics_storage: "denied" }],
      ["consent", "update", { analytics_storage: "granted" }],
    ]);
  });
});

describe("withdrawing consent", () => {
  it("deletes the GA cookies and keeps the others", () => {
    document.cookie = "_ga=GA1.1.1; path=/";
    document.cookie = "_ga_TEST=GS1.1.1; path=/";
    document.cookie = "cj_cookies=refuse; path=/";

    disableAnalytics(window);

    expect(document.cookie).toBe("cj_cookies=refuse");
    expect((window as TestWindow).gtag).toBeUndefined();
  });

  it("tries the host and each parent domain", () => {
    expect(cookieDomains("www.club-jdr.fr")).toEqual(["", ".www.club-jdr.fr", ".club-jdr.fr"]);
    expect(cookieDomains("localhost")).toEqual([""]);
  });
});
