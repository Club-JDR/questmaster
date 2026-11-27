/**
 * Google Analytics 4, loaded only once the visitor accepts (CNIL): Consent
 * Mode v2 with every purpose denied by default, then analytics alone granted.
 * Ads stay denied: the site shows none. No Nuxt context here (plain browser
 * code, unit-tested in test/analytics.test.ts).
 */

/** The visitor's answer to the banner, kept in the consent cookie. */
export type Consent = "accepte" | "refuse";

/** First-party cookie holding the answer (strictly necessary: no consent needed). */
export const CONSENT_COOKIE = "cj_cookies";

/** The answer is asked again after six months (CNIL). */
export const CONSENT_MAX_AGE = 60 * 60 * 24 * 182;

/** GA cookies live 13 months at most (CNIL), not GA's default 2 years. */
export const GA_COOKIE_EXPIRES = 60 * 60 * 24 * 395;

export const GTAG_URL = "https://www.googletagmanager.com/gtag/js";

type Gtag = (...args: unknown[]) => void;

interface GtagWindow {
  dataLayer?: unknown[];
  gtag?: Gtag;
}

/**
 * Read a consent cookie value.
 *
 * @param value - The raw cookie value, if any.
 * @returns The answer, or null when there is none (or an unknown value).
 */
export function parseConsent(value: string | null | undefined): Consent | null {
  return value === "accepte" || value === "refuse" ? value : null;
}

function gtagOf(win: Window): Gtag {
  const w = win as Window & GtagWindow;
  if (!w.gtag) {
    w.dataLayer = w.dataLayer ?? [];
    // gtag.js reads the `arguments` object itself, not an array.
    w.gtag = function gtag() {
      // eslint-disable-next-line prefer-rest-params
      w.dataLayer!.push(arguments);
    };
  }
  return w.gtag;
}

/**
 * Grant analytics and load the GA tag (once per page).
 *
 * @param win - The browser window.
 * @param measurementId - The GA4 measurement id (`G-…`).
 */
export function enableAnalytics(win: Window, measurementId: string): void {
  const first = !(win as Window & GtagWindow).gtag;
  const gtag = gtagOf(win);
  if (first) {
    gtag("consent", "default", {
      analytics_storage: "denied",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
    });
  }
  gtag("consent", "update", { analytics_storage: "granted" });
  if (!first) return;
  gtag("js", new Date());
  gtag("config", measurementId, { cookie_expires: GA_COOKIE_EXPIRES });
  const script = win.document.createElement("script");
  script.async = true;
  script.src = `${GTAG_URL}?id=${encodeURIComponent(measurementId)}`;
  win.document.head.appendChild(script);
}

/**
 * Withdraw consent: deny analytics again and delete the GA cookies already set.
 *
 * @param win - The browser window.
 */
export function disableAnalytics(win: Window): void {
  if ((win as Window & GtagWindow).gtag) {
    gtagOf(win)("consent", "update", { analytics_storage: "denied" });
  }
  const names = win.document.cookie
    .split(";")
    .map((pair) => pair.split("=")[0]!.trim())
    .filter((name) => name === "_ga" || name.startsWith("_ga_"));
  for (const name of names) {
    for (const domain of cookieDomains(win.location.hostname)) {
      const scope = domain ? `; domain=${domain}` : "";
      win.document.cookie = `${name}=; Max-Age=0; path=/${scope}`;
    }
  }
}

/**
 * The domains a cookie of this host may be set on: none (host only), then the
 * host and each parent domain (GA sets its cookies on the widest one).
 *
 * @param hostname - The page's host name.
 * @returns The `domain=` values to try, `""` meaning none.
 */
export function cookieDomains(hostname: string): string[] {
  const labels = hostname.split(".");
  const domains = [""];
  for (let i = 0; i < labels.length - 1; i++) {
    domains.push(`.${labels.slice(i).join(".")}`);
  }
  return domains;
}
