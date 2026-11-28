import { describe, expect, it } from "vitest";

import { revealAnchor } from "../app/utils/revealAnchor";

function page(html: string): void {
  document.body.innerHTML = `<div class="prose">${html}</div>`;
}

describe("an address pointing into folded content", () => {
  it("opens the block the fragment names", () => {
    page('<details id="professions"><summary>Professions</summary><p>Antiquaire</p></details>');
    const target = revealAnchor("#professions");
    expect(target?.id).toBe("professions");
    expect((target as HTMLDetailsElement).open).toBe(true);
  });

  it("opens every block around a heading inside", () => {
    page(
      '<details id="a"><summary>A</summary><details id="b"><summary>B</summary>' +
        '<h3 id="phobie-des-araignees">Arachnophobie</h3></details></details>',
    );
    revealAnchor("phobie-des-araignees");
    expect([...document.querySelectorAll("details")].every((d) => d.open)).toBe(true);
  });

  it("reads a percent-encoded fragment", () => {
    page('<details><summary>É</summary><h3 id="équipement">Équipement</h3></details>');
    expect(revealAnchor("#%C3%A9quipement")?.id).toBe("équipement");
    expect(document.querySelector("details")!.open).toBe(true);
  });

  it("leaves the page alone when the fragment names nothing", () => {
    page('<details id="x"><summary>X</summary></details>');
    expect(revealAnchor("#inconnu")).toBeNull();
    expect(revealAnchor("")).toBeNull();
    expect(revealAnchor("#%E0%A4%A")).toBeNull();
    expect(document.querySelector("details")!.open).toBe(false);
  });
});
