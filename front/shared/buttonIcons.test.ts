/**
 * The icons of the buttons are all drawn at one size (charte, « Composants »): `main.css` sets
 * them a size above the button's text, so no icon in a button sets a size of its own; and a ×
 * alone is always `CloseButton`.
 */
import { describe, expect, it } from "vitest";

const SIZES = /\btext-(?:xs|sm|base|lg|xl|[2-9]xl)\b/;

/** The icons (`<i>`) inside the buttons of a source, with their static and bound classes. */
function buttonIcons(source: string): string[] {
  const buttons = source.matchAll(/<(button|a|summary|RouterLink|label)\b([^>]*)>([\s\S]*?)<\/\1>/g);
  return [...buttons]
    .filter((match) => /\bclass="[^"]*\bbtn\b/.test(match[2]!))
    .flatMap((match) => [...match[3]!.matchAll(/<i\b[^>]*>/g)].map((icon) => icon[0]));
}

/** Every component's source. */
const sources = () =>
  import.meta.glob<string>(["../qm/**/*.vue", "./**/*.vue", "!**/node_modules/**"], {
    eager: true,
    query: "?raw",
    import: "default",
  });

describe("the buttons' icons", () => {
  it("have no size of their own", () => {
    expect(Object.keys(sources()).length).toBeGreaterThan(100);
    const offending = Object.entries(sources()).flatMap(([path, source]) =>
      buttonIcons(source)
        .filter((icon) => SIZES.test(icon))
        .map((icon) => `${path}: ${icon}`),
    );
    expect(offending).toEqual([]);
  });

  it("close and take out through CloseButton, one shape", () => {
    const offending = Object.entries(sources())
      .filter(([path]) => !path.endsWith("/CloseButton.vue"))
      .flatMap(([path, source]) =>
        [...source.matchAll(/<(button|a)\b([^>]*)>\s*<i\b[^>]*\bclass="ph ph-x"[^>]*><\/i>\s*<\/\1>/g)].map(
          (match) => `${path}: ${match[0].replace(/\s+/g, " ")}`,
        ),
      );
    expect(offending).toEqual([]);
  });

  it("finds the icons of a button, not those beside it", () => {
    const source = `
      <button type="button" class="btn btn-sm" @click="open = !open"><i class="ph ph-x text-lg"></i></button>
      <i class="ph ph-user-circle-dashed text-2xl"></i>`;
    expect(buttonIcons(source)).toEqual(['<i class="ph ph-x text-lg">']);
  });
});
