/**
 * The shared shapes of the charte (« Composants »), checked in every component's source: a
 * dialog's way back is a ghost button, a refusal in a form is a line and never a banner (a
 * standing warning on the form, `role="note"`, may be one), a banner is 14 px, a form's labels
 * and hints are the pair of `@shared/forms`, an empty list is `EmptyState`.
 */
import { describe, expect, it } from "vitest";

/** Every component's source, by path. */
const sources = () =>
  import.meta.glob<string>(["../qm/**/*.vue", "./**/*.vue", "!**/node_modules/**"], {
    eager: true,
    query: "?raw",
    import: "default",
  });

/** The offending matches of `pattern` in every source, as `path: match`, `keep` filtering them. */
function offending(pattern: RegExp, keep: (match: RegExpMatchArray, path: string) => boolean = () => true): string[] {
  return Object.entries(sources()).flatMap(([path, source]) =>
    [...source.matchAll(pattern)].filter((match) => keep(match, path)).map((match) => `${path}: ${match[0].replace(/\s+/g, " ")}`),
  );
}

/** The opening tags of the banners (`class="alert …"`). */
const BANNER = /<\w+\b(?:[^>"]|"[^"]*")*?\bclass="(alert\b[^"]*)"(?:[^>"]|"[^"]*")*>/g;

/** Banners of their own: the « view as » strip over the page, the toast of a stale page. */
const OWN_BANNERS = ["/ViewAsBanner.vue", "/StaleToast.vue"];

describe("the charte's components", () => {
  it("make a dialog's way back a ghost button", () => {
    expect(Object.keys(sources()).length).toBeGreaterThan(100);
    const pattern = /<(button|RouterLink)\b([^>]*\bclass="[^"]*\bbtn\b[^"]*"[^>]*)>\s*(?:Annuler|Fermer|Garder|Continuer l'édition)\s*<\/\1>/g;
    expect(offending(pattern, (match) => !/\bbtn-ghost\b/.test(match[2]!))).toEqual([]);
  });

  it("say a form's refusal on a line, never in a banner", () => {
    const forms = Object.entries(sources()).flatMap(([path, source]) =>
      [...source.matchAll(/<form\b[\s\S]*?<\/form>/g)].flatMap((form) =>
        [...form[0].matchAll(BANNER)]
          .filter((banner) => !/role="note"/.test(banner[0]))
          .filter((banner) => /\balert-error\b/.test(banner[1]!) || /role="alert"/.test(banner[0]))
          .map((banner) => `${path}: ${banner[0]}`),
      ),
    );
    expect(forms).toEqual([]);
  });

  it("write a banner and an error line at 14 px", () => {
    const banners = offending(BANNER, (match, path) => !OWN_BANNERS.some((own) => path.endsWith(own)) && !/\btext-sm\b/.test(match[1]!));
    const lines = offending(/<(p|span)\b[^>]*\brole="alert"[^>]*>/g, (match) => /\btext-error-accent\b/.test(match[0]) && !/\btext-sm\b/.test(match[0]));
    expect([...banners, ...lines]).toEqual([]);
  });

  it("label and hint a field with the pair of @shared/forms", () => {
    const greyLabels = offending(/<label\b[^>]*\bfor=[^>]*\bclass="[^"]*text-base-content\/70[^"]*"[^>]*>/g);
    const localPairs = offending(/^const (LABEL|HINT) = "/gm, (_, path) => !path.endsWith("/ClubHeader.vue"));
    const smallHints = offending(/<p\b[^>]*\bid="[^"]*"[^>]*\bclass="text-xs text-base-content\/70\b[^"]*"/g);
    expect([...greyLabels, ...localPairs, ...smallHints]).toEqual([]);
  });

  it("word an action as an infinitive, never a state nor « Retour »", () => {
    const button = /<(button|a|RouterLink)\b(?:[^>"]|"[^"]*")*\bclass="[^"]*\bbtn\b[^"]*"(?:[^>"]|"[^"]*")*>([\s\S]*?)<\/\1>/g;
    const label = (match: RegExpMatchArray) => match[2]!.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
    const wrong = (match: RegExpMatchArray) => /^(\p{L}+ées?|\p{L}+és?|Je \p{L}+|Retour\b.*)$/u.test(label(match));
    expect(offending(button, wrong)).toEqual([]);
  });

  it("say an empty list through EmptyState", () => {
    expect(offending(/<td\b[^>]*colspan[^>]*class="[^"]*text-center text-base-content\/70[^"]*"/g)).toEqual([]);
  });

  it("give a page's empty list its icon, a table cell's its phrase alone", () => {
    const empty = /(<td\b[^>]*>\s*)?<EmptyState\b(?:[^>"]|"[^"]*")*>/g;
    const bare = (match: RegExpMatchArray) => !match[1] && !/\b(section|:?icon=)/.test(match[0]);
    expect(offending(empty, bare)).toEqual([]);
  });
});
