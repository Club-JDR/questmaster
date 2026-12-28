import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { GamePage } from "../../gameDetails";
import GameRoster from "./GameRoster.vue";

const PLAYERS = ["Alice", "Bob", "Chloé"].map((name, index) => ({ id: String(index + 1), name, avatar: "/a.webp" }));

function game(players = PLAYERS, status = "open"): GamePage {
  return {
    status,
    players,
    viewers: [],
    party_size: 4,
    party_selection: false,
    open_to_viewers: false,
    xp: "all",
    characters: "with_gm",
    system: { id: 3, name: "Cthulhu", icon: null },
    system_stats: {
      gm: null,
      players: { "2": { oneshots: 2, campaigns: 1, sessions: 4 }, "3": { oneshots: 0, campaigns: 2, sessions: 23 } },
    },
    declared_experience: { "1": 5 },
  } as unknown as GamePage;
}

const remove = vi.fn<(ids: string[]) => Promise<boolean>>();
const add = vi.fn<(id: string) => Promise<boolean>>();

function mountRoster(props: Partial<{ game: GamePage; canManage: boolean; error: string; busy: boolean }> = {}) {
  return mount(GameRoster, {
    props: { game: game(), canManage: true, busy: false, locked: false, error: "", remove, add, ...props },
    attachTo: document.body,
    global: { stubs: { RouterLink: { props: ["to"], template: "<a :href=\"to\"><slot /></a>" } } },
  });
}
type Roster = ReturnType<typeof mountRoster>;

const mark = (wrapper: Roster, name: string) => wrapper.get(`button[aria-label="Retirer ${name}"]`);
const button = (wrapper: Roster, text: string) =>
  wrapper.findAll("button").find((each) => each.text() === text)!;

beforeEach(() => {
  remove.mockReset().mockResolvedValue(true);
  add.mockReset().mockResolvedValue(true);
});
afterEach(() => {
  document.body.innerHTML = "";
});

describe("GameRoster", () => {
  it("badges each player with their tier on the system, named for screen readers", () => {
    const wrapper = mountRoster({ canManage: false });
    expect(wrapper.findAll("[data-tier]").map((badge) => badge.attributes("data-tier"))).toEqual([
      "new",
      "some",
      "regular",
    ]);
    expect(wrapper.get('a[aria-label^="Profil de Bob"]').attributes("aria-label")).toBe(
      "Profil de Bob, A déjà joué sur QM",
    );
  });

  it("tells sessions on QM and the declared experience in the tooltip", () => {
    const tips = mountRoster({ canManage: false }).findAll(".tooltip-content").map((tip) => tip.text());
    expect(tips[0]).toContain("Pas encore de session de Cthulhu sur QM");
    expect(tips[0]).toContain("Expérience JDR déclarée : Vétéran·e");
    expect(tips[1]).toContain("4 sessions de Cthulhu");
    expect(tips[1]).toContain("1 campagne · 2 one-shots");
    expect(tips[1]).not.toContain("Expérience JDR déclarée");
    expect(tips[2]).toContain("2 campagnes");
    expect(tips[2]).not.toContain("one-shot");
  });

  it("gives the tiers' legend in its footer, for touch screens", () => {
    const legend = mountRoster().get("[data-testid=tier-legend]").text();
    expect(legend).toContain("Sessions sur QM :");
    expect(legend).toContain("Régulier·ère sur QM : 10+");
    expect(mountRoster({ game: game([]) }).find("[data-testid=tier-legend]").exists()).toBe(false);
  });

  it.each([
    ["a player", { canManage: false }],
    ["a draft's GM", { game: game(PLAYERS, "draft") }],
    ["an archived game's GM", { game: game(PLAYERS, "archived") }],
  ])("has no tools for %s", (_who, props) => {
    expect(mountRoster(props).findAll("button")).toHaveLength(0);
  });

  it("tells the applicant limit while a game on selection is open", () => {
    const limited = { party_selection: true, candidate_limit: 20 };
    expect(mountRoster({ game: { ...game(), ...limited } }).text()).toContain("20 candidatures max.");
    expect(mountRoster({ game: { ...game(), ...limited, candidate_limit: null } }).text()).not.toContain("candidatures max.");
    expect(mountRoster({ game: { ...game(PLAYERS, "closed"), ...limited } }).text()).not.toContain("candidatures max.");
  });

  it("marks players, sends nothing until confirmed, then removes them together", async () => {
    const wrapper = mountRoster();
    await mark(wrapper, "Alice").trigger("click");
    await mark(wrapper, "Bob").trigger("click");
    expect(mark(wrapper, "Bob").attributes("aria-pressed")).toBe("true");
    expect(wrapper.get("[role=status]").text()).toBe("2 joueur·euses à retirer");
    expect(wrapper.get("#roster-removal").text()).toContain("Alice, Bob");
    expect(remove).not.toHaveBeenCalled();

    remove.mockImplementation(async () => {
      await wrapper.setProps({ game: game([PLAYERS[2]!]) });
      return true;
    });
    await button(wrapper, "Retirer").trigger("click");
    await flushPromises();
    expect(remove).toHaveBeenCalledExactlyOnceWith(["1", "2"]);
    expect(wrapper.find("#roster-removal").exists()).toBe(false);
    expect(document.activeElement).toBe(mark(wrapper, "Chloé").element);
  });

  it("focuses the add button once nobody is left", async () => {
    const wrapper = mountRoster({ game: game([PLAYERS[0]!]) });
    await mark(wrapper, "Alice").trigger("click");
    remove.mockImplementation(async () => {
      await wrapper.setProps({ game: game([]) });
      return true;
    });
    await button(wrapper, "Retirer").trigger("click");
    await flushPromises();
    expect(document.activeElement?.getAttribute("aria-controls")).toBe("roster-add");
  });

  it("unmarks on a second click, and all on cancel", async () => {
    const wrapper = mountRoster();
    await mark(wrapper, "Alice").trigger("click");
    await mark(wrapper, "Alice").trigger("click");
    expect(wrapper.find("#roster-removal").exists()).toBe(false);

    await mark(wrapper, "Bob").trigger("click");
    await button(wrapper, "Annuler").trigger("click");
    await flushPromises();
    expect(wrapper.find("#roster-removal").exists()).toBe(false);
    expect(document.activeElement).toBe(mark(wrapper, "Bob").element);
    expect(remove).not.toHaveBeenCalled();
  });

  it("drops the mark of a player who left, for good", async () => {
    const wrapper = mountRoster();
    await mark(wrapper, "Alice").trigger("click");
    await wrapper.setProps({ game: game(PLAYERS.slice(1)) });
    expect(wrapper.find("#roster-removal").exists()).toBe(false);
    await wrapper.setProps({ game: game() });
    expect(mark(wrapper, "Alice").attributes("aria-pressed")).toBe("false");
  });

  it("keeps those not removed marked when it fails, and focuses the retry", async () => {
    const wrapper = mountRoster();
    await mark(wrapper, "Alice").trigger("click");
    await mark(wrapper, "Bob").trigger("click");
    remove.mockImplementation(async () => {
      await wrapper.setProps({ game: game(PLAYERS.slice(1)), error: "Erreur." });
      return false;
    });
    await button(wrapper, "Retirer").trigger("click");
    await flushPromises();
    expect(wrapper.get("#roster-removal").text()).toContain("1 joueur·euse : Bob");
    expect(wrapper.get("[role=alert]").text()).toBe("Erreur.");
    expect(document.activeElement).toBe(button(wrapper, "Retirer").element);
  });

  it("adds a member, then waits for the next one", async () => {
    const wrapper = mountRoster();
    const opener = wrapper.get('[aria-controls="roster-add"]');
    expect(opener.attributes("aria-expanded")).toBe("false");
    await opener.trigger("click");
    await flushPromises();
    const input = wrapper.get<HTMLInputElement>("#add-player");
    expect(document.activeElement).toBe(input.element);

    await input.setValue("123456789012345678");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(add).toHaveBeenCalledExactlyOnceWith("123456789012345678");
    expect(input.element.value).toBe("");
    expect(document.activeElement).toBe(input.element);
  });

  it("keeps the typed member when the add is refused", async () => {
    add.mockResolvedValue(false);
    const wrapper = mountRoster();
    await wrapper.get('[aria-controls="roster-add"]').trigger("click");
    await wrapper.get("#add-player").setValue("123456789012345678");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(wrapper.get<HTMLInputElement>("#add-player").element.value).toBe("123456789012345678");
  });

  it("closes the add form on Escape, focus back on its button", async () => {
    const wrapper = mountRoster();
    await wrapper.get('[aria-controls="roster-add"]').trigger("click");
    await wrapper.get("#add-player").trigger("keydown", { key: "Escape" });
    await flushPromises();
    expect(wrapper.find("#add-player").exists()).toBe(false);
    expect(document.activeElement?.getAttribute("aria-controls")).toBe("roster-add");
  });
});
