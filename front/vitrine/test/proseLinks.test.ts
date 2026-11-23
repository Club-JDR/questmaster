import { describe, expect, it } from "vitest";

import { inSiteTarget } from "../app/composables/useProseLinks";

const ORIGIN = "https://club-jdr.fr";

function clickOn(html: string, init: MouseEventInit = {}): MouseEvent {
  document.body.innerHTML = `<div class="prose">${html}</div>`;
  const target = document.querySelector("a span, a") as Element;
  const event = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0, ...init });
  Object.defineProperty(event, "target", { value: target });
  return event;
}

describe("links inside rendered content", () => {
  it("routes in-site links, relative or absolute", () => {
    expect(inSiteTarget(clickOn('<a href="/faq/">FAQ</a>'), ORIGIN, "/")).toBe("/faq/");
    expect(
      inSiteTarget(clickOn('<a href="https://club-jdr.fr/jeux/dnd5e/#ko">KO</a>'), ORIGIN, "/"),
    ).toBe("/jeux/dnd5e/#ko");
    expect(inSiteTarget(clickOn('<a href="/faq/"><span>FAQ</span></a>'), ORIGIN, "/")).toBe(
      "/faq/",
    );
  });

  it("leaves other sites, media files and same-page anchors to the browser", () => {
    expect(inSiteTarget(clickOn('<a href="https://discord.com/x">D</a>'), ORIGIN, "/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="/media/2026/11/a.pdf">PDF</a>'), ORIGIN, "/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="#regles">Règles</a>'), ORIGIN, "/faq/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="/faq/#regles">Règles</a>'), ORIGIN, "/faq/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="mailto:contact@club-jdr.fr">M</a>'), ORIGIN, "/")).toBeNull();
  });

  it("leaves new-tab and download clicks to the browser", () => {
    expect(inSiteTarget(clickOn('<a href="/faq/">F</a>', { ctrlKey: true }), ORIGIN, "/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="/faq/">F</a>', { button: 1 }), ORIGIN, "/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="/faq/" target="_blank">F</a>'), ORIGIN, "/")).toBeNull();
    expect(inSiteTarget(clickOn('<a href="/f.pdf" download>F</a>'), ORIGIN, "/")).toBeNull();
  });

  it("ignores clicks outside a link", () => {
    document.body.innerHTML = "<p>Texte</p>";
    const event = new MouseEvent("click", { button: 0 });
    Object.defineProperty(event, "target", { value: document.querySelector("p") });
    expect(inSiteTarget(event, ORIGIN, "/")).toBeNull();
  });
});
