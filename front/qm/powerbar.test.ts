import { describe, expect, it } from "vitest";

import type { Schemas } from "@shared/api/client";

import { gameSearchSchema } from "./games";
import { paletteItems, type PaletteContext } from "./powerbar";

const user = (overrides: Partial<Schemas["User"]> = {}): Schemas["User"] => ({
  id: "1",
  name: "Alice",
  username: "alice",
  avatar: "/a.webp",
  not_player_as_of: null,
  can_post_games: true,
  is_gm: false,
  is_admin: false,
  is_player: true,
  permissions: [],
  ...overrides,
});

const HALLOWEEN = { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: true };
const NO_HITS: Schemas["QuickSearch"] = { games: [], gms: [], members: [], systems: [], events: [], trophies: [], help: [] };

function context(overrides: Partial<PaletteContext> = {}): PaletteContext {
  const viewer = overrides.user ?? null;
  return {
    user: viewer,
    schema: gameSearchSchema(
      { systems: [{ id: 4, name: "Alien" } as never], vtts: [], gms: [], events: [HALLOWEEN] },
      { drafts: Boolean(viewer?.is_gm), member: viewer !== null, gm: Boolean(viewer?.is_gm) },
    ),
    events: [HALLOWEEN, { ...HALLOWEEN, id: 2, name: "Été", active: false }],
    saved: [],
    hits: null,
    caret: 0,
    siteUrl: "https://club-jdr.fr",
    ...overrides,
  };
}

const labels = (items: ReturnType<typeof paletteItems>) => items.map((item) => item.label);
const targets = (items: ReturnType<typeof paletteItems>) =>
  items.map((item) => ("to" in item.action ? item.action.to : item.action.kind));

describe("the quick search, nothing typed", () => {
  it("offers the running event, the saved searches, quick filters, pages and actions", () => {
    const items = paletteItems("", context({ user: user({ is_gm: true }), saved: [{ id: "a", name: "Mes tables", query: "mine=player" }] }));

    expect([...new Set(items.map((item) => item.group))]).toEqual([
      "Événement en cours",
      "Mes recherches",
      "Requêtes rapides",
      "Pages",
      "Actions",
    ]);
    expect(items[0]).toMatchObject({ label: "Halloween", emoji: "🎃", action: { kind: "go", to: "/annonces/?event=7" } });
    expect(targets(items)).toContain("/annonces/?mine=player");
    expect(targets(items)).toContain("/annonces/?mine=gm&draft=on");
    // The search bar's ready-made searches: one's games whatever the status, the open ones fitting one's preferences.
    expect(targets(items)).toContain("/annonces/?mine=player&open=on&closed=on&archived=on");
    expect(targets(items)).toContain("/annonces/?mine=gm&open=on&closed=on&archived=on&draft=on");
    expect(targets(items)).toContain("/annonces/?fit=systems%2Cambiences%2Cvtts");
    expect(targets(items)).toContain("/annonces/?fit=availability");
    expect(labels(items)).toContain("Poster une annonce");
    expect(labels(items)).toContain("Me déconnecter");
  });

  it("keeps the members' entries from anonymous visitors", () => {
    const items = paletteItems("", context());
    expect(labels(items)).not.toContain("Je joue");
    expect(labels(items)).not.toContain("Poster une annonce");
    expect(labels(items)).not.toContain("Mon profil");
    expect(labels(items)).toContain("Me connecter (Discord)");
  });
});

describe("the quick search, a word", () => {
  const hits: Schemas["QuickSearch"] = {
    games: [{ slug: "station-hadley", name: "Station Hadley", type: "oneshot", status: "closed", system: "Alien", gm: "Alex" }],
    gms: [{ id: "9", name: "Alien Fan" }],
    members: [{ id: "12", name: "Alienor", avatar: "/a.webp" }],
    systems: [{ id: 4, name: "Alien" }],
    events: [{ id: 3, name: "Nuit Alien", emoji: null, color: null, active: false }],
    trophies: [{ id: 5, name: "Alien vaincu", icon: null }],
    help: [{ slug: "jouer-alien", title: "Comment jouer à Alien ?", category: "Jouer" }],
  };

  it("searches the list, then names games, events, systems, GMs, members, badges and help", () => {
    const items = paletteItems("alien", context({ hits, caret: 5 }));

    expect(items[0]).toMatchObject({ label: "Chercher « alien » dans les annonces", action: { to: "/annonces/?name=alien" } });
    expect(targets(items)).toEqual(
      expect.arrayContaining([
        "/annonces/station-hadley/",
        "/annonces/?event=3",
        "/annonces/?system=4",
        "/annonces/?gm=Alien+Fan",
        "/membres/12/",
        "/badges/classement/",
        "/aide/jouer-alien/",
      ]),
    );
    expect(items.find((item) => item.group === "Aide")).toMatchObject({ label: "Comment jouer à Alien ?", sub: "Jouer" });
    expect(items.find((item) => item.label === "Station Hadley")).toMatchObject({ hint: "Complète", sub: "Alien · MJ Alex" });
  });

  it("opens a badge's edit page for who manages them", () => {
    const items = paletteItems("alien", context({ hits, caret: 5, user: user({ permissions: ["trophy.manage"] }) }));
    expect(items.find((item) => item.label === "Alien vaincu")).toMatchObject({
      sub: "Modifier le badge (admin)",
      action: { to: "/admin/trophies/5/edit" },
    });
  });

  it("finds pages, actions and, for admins, admin sections", () => {
    expect(labels(paletteItems("stat", context()))).toContain("Statistiques");
    expect(labels(paletteItems("trophées", context()))).toContain("Classement");
    expect(labels(paletteItems("utilis", context()))).not.toContain("Utilisateurs");
    const admin = paletteItems("utilis", context({ user: user({ is_admin: true }) }));
    expect(admin.find((item) => item.label === "Utilisateurs")).toMatchObject({ group: "Admin", action: { to: "/admin/users/" } });
  });

  it("completes the filter a word starts", () => {
    const items = paletteItems("typ", context({ caret: 3, hits: NO_HITS }));
    expect(items[0]).toMatchObject({ label: "type:", action: { kind: "complete", text: "type:", caret: 5 } });
  });
});

describe("the quick search, filters", () => {
  it("completes a filter's values and opens the list with the filters", () => {
    const member = user({ is_gm: true });
    const completing = paletteItems("moi:", context({ user: member, caret: 4 }));
    expect(labels(completing)).toEqual(["joueur·euse", "mj"]);

    const typed = "moi:mj type:campagne";
    const items = paletteItems(typed, context({ user: member, caret: typed.length }));
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      label: "Voir les annonces filtrées",
      action: { to: "/annonces/?mine=gm&campaign=on" },
    });
  });

  it("offers nothing to open for a mistyped filter", () => {
    expect(labels(paletteItems("statut:complte", context({ caret: 0 })))).toEqual([]);
  });
});
