/**
 * The visitor's cookie choice (GA4 audience measurement), shared by the
 * banner, the footer's "Gérer les cookies" and the analytics plugin.
 */
import type { Ref } from "vue";

export interface ConsentState {
  /** Whether a GA measurement id is configured (else: no banner, no tag). */
  enabled: boolean;
  /** The stored answer, null until the visitor chooses. */
  choice: Ref<Consent | null>;
  /** Whether the banner was reopened from the footer. */
  reopened: Ref<boolean>;
  /** Store an answer for six months and close the banner. */
  choose: (answer: Consent) => void;
}

/** Whether this tab has read the cookie into the state yet. */
let cookieRead = false;

/**
 * The consent state of this page.
 *
 * The choice is read in the browser only. Pages are cached (`swr` in
 * `routeRules`), and Nitro renders a cached page without the request's cookies:
 * read on the server, the choice would always be "not answered yet", and a
 * visitor who answered would get the banner again and no tag.
 *
 * @returns The shared state and the way to answer.
 */
export function useConsent(): ConsentState {
  const config = useRuntimeConfig().public;
  const cookie = useCookie<string | null>(CONSENT_COOKIE, {
    maxAge: CONSENT_MAX_AGE,
    path: "/",
    sameSite: "lax",
    secure: config.siteUrl.startsWith("https:"),
    encode: (value) => value ?? "",
    decode: (value) => value ?? null,
  });
  const choice = useState<Consent | null>("consent-choice", () => null);
  if (import.meta.client && !cookieRead) {
    cookieRead = true;
    choice.value = parseConsent(cookie.value);
  }
  const reopened = useState("consent-reopened", () => false);

  return {
    enabled: Boolean(config.gaId),
    choice,
    reopened,
    choose(answer) {
      cookie.value = answer;
      choice.value = answer;
      reopened.value = false;
    },
  };
}
