import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import DiscordCommandsPage from "./DiscordCommandsPage.vue";

describe("DiscordCommandsPage", () => {
  it("groups the commands by who may use them", () => {
    const wrapper = mount(DiscordCommandsPage);
    const sections = wrapper.findAll("section");

    expect(sections.map((section) => section.get("h2").text())).toEqual([
      "Pour les joueur·euses",
      "Pour les MJs",
      "Pour les admins",
    ]);
    const names = (index: number) =>
      sections[index]!.findAll("[data-command]").map((row) => row.attributes("data-command"));
    expect(names(0)).toEqual(["info", "signaler", "aide", "badges", "mon-agenda", "role-mj"]);
    expect(names(2)).toEqual(["avertir", "infractions", "todo", "decision", "accueillir", "Ajouter à la todo"]);
  });

  it("gives each command where it works, who may use it, its use and an example", () => {
    const wrapper = mount(DiscordCommandsPage);
    const row = wrapper.get('[data-command="ajouter-session"]');

    expect(row.get("summary").text()).toContain("/ajouter-session");
    expect(row.get("summary").text()).toContain("debut [duree] [fin]");
    expect(row.get("summary").text()).toContain("Salon de partie");
    expect(row.get("summary").text()).toContain("MJ");
    expect(row.text()).toContain("fin est prioritaire sur duree");
    expect(row.get("pre").text()).toContain("/ajouter-session debut: 31/12/2026 20:30 duree: 2h30");

    const anywhere = wrapper.get('[data-command="badges"]').get("summary").text();
    expect(anywhere).toContain("Partout");
    expect(anywhere).toContain("Joueur·euses");
  });
});
