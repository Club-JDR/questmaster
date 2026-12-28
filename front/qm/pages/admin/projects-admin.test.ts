import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import {
  answerTally,
  idleText,
  milestonesMet,
  taskStatus,
  logAuthor,
  logText,
  type Project,
  type ProjectLogEntry,
  type ProjectValidation,
} from "../../admin/projects";
import ProjectsAdminPage from "./ProjectsAdminPage.vue";
import ProjectStatsAdminPage from "./ProjectStatsAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "111111111111111111", is_admin: true, permissions: [] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

enableAutoUnmount(afterEach);

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/projets/", component: ProjectsAdminPage, meta: { admin: { permission: null } } },
  { path: "/admin/projets/statistiques/", component: ProjectStatsAdminPage, meta: { admin: { permission: null } } },
];
const ADA = { id: "111111111111111111", name: "Ada", avatar: "/a.webp" };
const BOB = { id: "222222222222222222", name: "Bob", avatar: "/b.webp" };
const EVENT = { id: 1, name: "Événement" };
const TOOL = { id: 2, name: "Vie du club" };

const PROJECT: Project = {
  id: 4,
  title: "Convention",
  kind: EVENT,
  status: "active",
  lead: BOB,
  interested: [],
  due_on: "2027-04-12",
  idle_days: 21,
  opening: null,
  end_note: null,
  created_by: BOB,
  created_at: "2026-12-21T09:30:00+00:00",
  ended_at: null,
  post_url: "https://discord.com/channels/1/2",
  last_message_at: null,
  waiting_for: null,
  milestones: [{ id: 9, title: "Salle", due_on: "2099-03-01", lead: ADA, done_at: null }],
  validations: [],
  frame_id: null,
  tasks: [],
  log: [{ id: 1, user: BOB, action: "created", detail: null, created_at: "2026-12-21T09:30:00+00:00" }],
};
const VALIDATION: ProjectValidation = {
  id: 7,
  kind: "validation",
  recap: "Une journée le 12 avril.",
  due_on: "2027-01-15",
  asked_by: BOB,
  created_at: "2026-12-21T09:30:00+00:00",
  closed_at: null,
  closed_by: null,
  conclusion: null,
  majority: "two_thirds",
  min_votes: 3,
  closes_early: true,
  outcome: null,
  answers: [{ user: BOB, choice: "objection", comment: "Trop tôt.", answered_at: "2026-12-21T10:00:00+00:00" }],
};
const FIGURES = { opened: 3, finished: 2, dropped: 1, median_days: 40, milestones_due: 4, milestones_met: 3 };
const STATS = {
  year: 2026,
  years: [2026, 2025],
  total: FIGURES,
  kinds: [
    { kind: EVENT, ...FIGURES },
    { kind: TOOL, opened: 0, finished: 0, dropped: 0, median_days: null, milestones_due: 0, milestones_met: 0 },
  ],
};
const ENDED: Project = { ...PROJECT, id: 5, title: "Logo", status: "dropped", end_note: "Plus de budget.", ended_at: "2026-12-22T09:30:00+00:00" };

/** The API answering with these projects; `alone` is the one asked by its id. */
function serve(projects: Project[], { forum = true, alone }: { forum?: boolean; alone?: Project } = {}): void {
  apiGet.mockImplementation((path: string) => {
    if (path === "/projects/counts/") return Promise.resolve({ open: 1, mine: 0, to_answer: 1, waiting: 0, closed: 1, forum_set: forum });
    if (path === "/project-kinds/") return Promise.resolve([EVENT, TOOL]);
    if (path === "/projects/admins/") return Promise.resolve([ADA, BOB]);
    if (path === "/projects/stats/") return Promise.resolve(STATS);
    if (path === "/projects/") return Promise.resolve({ items: projects, total: projects.length, page: 1, per_page: 25, pages: 1 });
    return alone ? Promise.resolve(alone) : Promise.reject(new ApiError(404, "NOT_FOUND", "gone"));
  });
}

const mountPage = async (query = "") => (await mountAdmin(ROUTES, `/admin/projets/${query}`)).wrapper;
type Scope = Pick<VueWrapper, "findAll">;
const button = (scope: Scope, text: string) => scope.findAll("button").find((each) => each.text() === text)!;
async function click(scope: Scope, text: string): Promise<void> {
  await button(scope, text).trigger("click");
  await flushPromises();
}
const dialog = (wrapper: VueWrapper, text: string) => wrapper.findAll("dialog").find((each) => each.text().includes(text))!;
const asked = () => apiGet.mock.calls.filter(([path]) => path === "/projects/").at(-1)![2];

beforeEach(() => {
  serve([PROJECT]);
  apiSend.mockResolvedValue({});
});
afterEach(() => vi.resetAllMocks());

describe("the words of a project's log", () => {
  const entry = (action: string, detail: string | null = null) =>
    ({ id: 1, user: ADA, action, detail, created_at: "2026-12-21T09:30:00+00:00" }) as ProjectLogEntry;
  const people = new Map([[BOB.id, BOB.name]]);

  it("names the new person in charge and the status", () => {
    expect(logText(entry("lead_set", BOB.id), people)).toBe("a confié le projet à Bob");
    expect(logText(entry("status_set", "idea"), people)).toBe("a passé le projet en « Idée »");
    expect(logText(entry("on_hold", "Budget"), people)).toBe("a mis le projet en attente : « Budget »");
    expect(logText(entry("resumed"), people)).toBe("a repris le projet");
    expect(logText(entry("informed", "Devis reçu."), people)).toBe("a informé : « Devis reçu. »");
    expect(logText(entry("dropped", "Plus de budget."), people)).toBe("a abandonné le projet : « Plus de budget. »");
    expect(logText(entry("reminded_late", "Salle"), people)).toBe(
      "a signalé dans le post que le jalon « Salle » est dépassé",
    );
    expect(logAuthor({ ...entry("reminded_idle", "21"), user: null })).toBe("QuestMaster");
    expect(logAuthor({ ...entry("dropped"), user: null })).toBe("Ancien membre");
  });

  it("words a linked task and the milestones met", () => {
    const task = { id: 1, title: "Devis", status: "taken", assignee: ADA, done_by: null } as const;
    expect(taskStatus(task)).toBe("Prise par Ada");
    expect(taskStatus({ ...task, status: "done", done_by: BOB })).toBe("Faite par Bob");
    expect(taskStatus({ ...task, status: "unassigned", assignee: null })).toBe("À prendre");
    expect(logText(entry("task_added", "Devis"), people)).toBe("a créé la tâche liée « Devis »");
    expect(milestonesMet(FIGURES)).toBe("3 sur 4");
    expect(milestonesMet({ ...FIGURES, milestones_due: 0 })).toBe("—");
  });

  it("words a validation's lines and tally", () => {
    expect(logText(entry("validation_answered", "no_opinion"), people)).toBe("a répondu « Sans avis » à la demande d'avis");
    expect(logText(entry("validation_closed", "Adopté."), people)).toBe("a clos la demande d'avis : « Adopté. »");
    expect(logText(entry("validation_asked", "consultation 2027-01-15"), people)).toBe(
      "a demandé une consultation pour le 15 janvier 2027",
    );
    expect(logAuthor({ ...entry("reminded_validation"), user: null })).toBe("QuestMaster");
    expect(logAuthor({ ...entry("validation_counted", "adopted"), user: null })).toBe("QuestMaster");
    expect(logText(entry("validation_counted", "adopted"), people)).toBe("a clos la validation : validée");
    expect(logText(entry("validation_concluded", "On y va."), people)).toBe("a conclu la validation : « On y va. »");
    expect(answerTally(VALIDATION)).toBe("1 objection");
    expect(answerTally({ ...VALIDATION, answers: [] })).toBe("Aucune réponse");
  });

  it("says a post is idle once nobody wrote for its period", () => {
    const at = (days: number) => new Date(Date.parse("2027-01-31T10:00:00Z") - days * 86_400_000).toISOString();
    const project = (days: number) => ({ ...PROJECT, last_message_at: at(days) });
    expect(idleText(project(21), "2027-01-31T10:00:00Z")).toBe("En sommeil : aucun message dans le post depuis 21 jours");
    expect(idleText(project(20), "2027-01-31T10:00:00Z")).toBeNull();
    expect(idleText(PROJECT)).toBeNull(); // not read yet
  });
});

describe("the admins' projects", () => {
  it("shows a project, its people, deadline and post", async () => {
    const card = (await mountPage()).get('[data-project="4"]');
    expect(card.text()).toContain("Convention");
    expect(card.text()).toContain("Événement");
    expect(card.text()).toContain("En cours");
    expect(card.text()).toContain("Bob");
    expect(card.text()).toContain("12 avril 2027");
    expect(card.get("a").attributes("href")).toBe(PROJECT.post_url);
  });

  it("asks the API for what the search says", async () => {
    await mountPage("?q=état:terminés type:\"Vie du club\" logo");
    expect(asked()).toMatchObject({ view: "closed", kind: 2, search: "logo" });
  });

  it("warns that no project can start without the forum", async () => {
    serve([], { forum: false });
    const wrapper = await mountPage();
    expect(wrapper.text()).toContain("Le forum des projets n'est pas réglé");
    expect(button(wrapper, "Nouveau projet").attributes("disabled")).toBeDefined();
  });

  it("says a type is needed before a project", async () => {
    apiGet.mockImplementation((path: string) =>
      path === "/project-kinds/"
        ? Promise.resolve([])
        : path === "/projects/counts/"
          ? Promise.resolve({ open: 0, mine: 0, closed: 0, forum_set: true })
          : Promise.resolve(path === "/projects/" ? { items: [], total: 0, page: 1, per_page: 25, pages: 1 } : []),
    );
    const wrapper = await mountPage();
    expect(wrapper.text()).toContain("Aucun type de projet : ajoutez-en un");
    expect(button(wrapper, "Nouveau projet").attributes("aria-describedby")).toBe("project-cannot-start");
  });

  it("creates a project the admin leads, its post opened by the bot", async () => {
    const wrapper = await mountPage();
    await click(wrapper, "Nouveau projet");
    const form = dialog(wrapper, "Nouveau projet").get("form");
    await form.get("input.input").setValue("Soirée jeux");
    await form.get("textarea").setValue(" Une soirée par mois. ");
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/", {}, {
      title: "Soirée jeux",
      kind_id: EVENT.id,
      lead_id: ADA.id,
      due_on: null,
      idle_days: 21,
      opening: "Une soirée par mois.",
      post: null,
    });
    expect(wrapper.text()).toContain("le bot ouvre son post");
  });

  it("keeps the form open, in French, when the post is already followed", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "PROJECT_POST_KNOWN", "Known."));
    const wrapper = await mountPage();
    await click(wrapper, "Nouveau projet");
    const creation = dialog(wrapper, "Nouveau projet");
    await creation.get("input.input").setValue("Ancien");
    await creation.findAll("input.input").at(-1)!.setValue("https://discord.com/channels/1/2");
    await creation.get("form").trigger("submit");
    await flushPromises();

    expect(creation.get('[role="alert"]').text()).toBe("Ce post est déjà suivi par un projet.");
  });

  it("changes the status of an open project", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier le projet");
    expect(edition.find('input[type="date"]').exists()).toBe(false); // the deadline is a milestone
    expect(edition.findAll("select")[1]!.findAll("option").map((o) => o.text())).toEqual(["Idée", "En cours"]);
    await edition.findAll("select")[1]!.setValue("idea");
    await edition.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/projects/{projectId}/", { projectId: 4 }, {
      title: "Convention",
      kind_id: EVENT.id,
      lead_id: BOB.id,
      idle_days: 21,
      status: "idea",
    });
  });

  it("leaves the status of a project on hold to « Reprendre »", async () => {
    serve([{ ...PROJECT, status: "paused", waiting_for: "Budget" }]);
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier le projet");
    expect(edition.findAll("select")).toHaveLength(2); // the type and the person in charge
    await edition.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend.mock.calls.at(-1)![3]).not.toHaveProperty("status");
  });

  it("follows a project", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Ça m'intéresse");
    expect(apiSend).toHaveBeenCalledWith("put", "/projects/{projectId}/interest/", { projectId: 4 }, { interested: true });
    expect(wrapper.text()).toContain("Vous suivez « Convention ».");
  });

  it("abandons a project with its reason", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Abandonner");
    const end = dialog(wrapper, "Abandonner le projet");
    expect(end.get("textarea").attributes("required")).toBeDefined();
    await end.get("textarea").setValue("Plus de budget.");
    await end.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/drop/", { projectId: 4 }, { note: "Plus de budget." });
  });

  it("reopens an ended project, showing why it ended", async () => {
    serve([ENDED]);
    const wrapper = await mountPage("?q=état:terminés");
    const card = wrapper.get('[data-project="5"]');
    expect(card.text()).toContain("Plus de budget.");
    expect(button(card, "Modifier")).toBeUndefined();
    await click(card, "Rouvrir");
    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/reopen/", { projectId: 5 });
  });

  it("shows apart the project its post links to", async () => {
    serve([], { alone: ENDED });
    const wrapper = await mountPage("?projet=5");
    expect(wrapper.text()).toContain("Projet demandé");
    expect(wrapper.get('[data-project="5"]').text()).toContain("Logo");
  });

  it("says in French that a type in use cannot go", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "PROJECT_KIND_USED", "Used."));
    const wrapper = await mountPage();
    await click(wrapper, "Types");
    const kinds = dialog(wrapper, "Types de projet");
    await kinds.get('button[aria-label="Supprimer Événement"]').trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/project-kinds/{kindId}/", { kindId: 1 });
    expect(kinds.get('[role="alert"]').text()).toContain("Des projets ont ce type");
  });

  it("adds a milestone with its own person in charge", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Nouveau jalon");
    const form = dialog(wrapper, "Nouveau jalon");
    await form.get("input.input").setValue("Devis");
    await form.get('input[type="date"]').setValue("2027-02-01");
    await form.get("select").setValue(BOB.id);
    await form.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/milestones/", { projectId: 4 }, {
      title: "Devis",
      due_on: "2027-02-01",
      lead_id: BOB.id,
    });
    expect(wrapper.text()).toContain("Jalon « Devis » ajouté.");
  });

  it("checks a milestone in place, and removes one", async () => {
    const card = (await mountPage()).get('[data-project="4"]');
    expect(card.text()).toMatch(/Jalons\s*\(0 sur 1\)/);
    await card.get('input[type="checkbox"]').setValue(true);
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/projects/{projectId}/milestones/{milestoneId}/",
      { projectId: 4, milestoneId: 9 },
      { done: true },
    );

    await card.get('button[aria-label="Retirer le jalon Salle"]').trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith("delete", "/projects/{projectId}/milestones/{milestoneId}/", {
      projectId: 4,
      milestoneId: 9,
    });
  });

  it("marks a passed milestone", async () => {
    serve([{ ...PROJECT, milestones: [{ ...PROJECT.milestones[0]!, due_on: "2020-01-01" }] }]);
    expect((await mountPage()).get('[data-project="4"]').text()).toContain(", dépassé");
  });

  it("asks for a validation with its kind, recap and day", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Demander un avis…");
    const form = dialog(wrapper, "Type de demande");
    expect(form.get<HTMLInputElement>('input[value="consultation"]').element.checked).toBe(true);
    await form.get('input[value="validation"]').setValue(true);
    await form.get("textarea").setValue("Une journée le 12 avril.");
    await form.get('input[type="date"]').setValue("2099-01-15");
    await form.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/validations/", { projectId: 4 }, {
      kind: "validation",
      recap: "Une journée le 12 avril.",
      due_on: "2099-01-15",
    });
    expect(wrapper.text()).toContain("Validation demandée");
  });

  it("shares a piece of news, posted and kept in the log", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Informer");
    const form = dialog(wrapper, "L'info à partager");
    await form.get("textarea").setValue("  La salle est réservée.  ");
    await form.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/inform/", { projectId: 4 }, {
      note: "La salle est réservée.",
    });
    expect(wrapper.text()).toContain("Info partagée");
  });

  it("offers no « Pour info » among the requests", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Demander un avis…");
    const form = dialog(wrapper, "Type de demande");
    expect(form.findAll('input[type="radio"]').map((each) => (each.element as HTMLInputElement).value)).toEqual([
      "consultation",
      "validation",
    ]);
  });

  it("answers the open validation in place, with the others' answers shown", async () => {
    serve([{ ...PROJECT, validations: [VALIDATION] }]);
    const card = (await mountPage()).get('[data-project="4"]');
    expect(card.text()).toContain("Une journée le 12 avril.");
    expect(card.text()).toContain("Objection");
    expect(card.text()).toContain("« Trop tôt. »");
    expect(card.findAll("button").some((b) => b.text().includes("Clore la demande"))).toBe(false); // Bob leads

    await card.get('input[type="radio"][value="agree"]').setValue(true);
    await card.get("section textarea").setValue("  Oui !  ");
    await card.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/projects/{projectId}/validations/{validationId}/answer/",
      { projectId: 4, validationId: 7 },
      { choice: "agree", comment: "Oui !" },
    );
  });

  it("puts a project on hold, saying what it waits for", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Mettre en attente");
    const form = dialog(wrapper, "En attente de quoi ?");
    expect(button(form, "Mettre en attente").attributes("disabled")).toBeDefined();
    await form.get("textarea").setValue(" La réponse de la mairie ");
    await form.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/hold/", { projectId: 4 }, {
      note: "La réponse de la mairie",
    });
    expect(wrapper.text()).toContain("« Convention » est en attente");
  });

  it("shows what a project on hold waits for, and resumes it", async () => {
    serve([{ ...PROJECT, status: "paused", waiting_for: "La réponse de la mairie" }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-project="4"]');
    expect(card.text()).toContain("En attente");
    expect(card.get("[data-project-waiting]").text()).toBe("La réponse de la mairie");
    expect(card.findAll("button").some((each) => each.text() === "Mettre en attente")).toBe(false);

    await click(card, "Reprendre");
    const form = dialog(wrapper, "Un mot pour la reprise");
    expect(form.text()).toContain("attendait : La réponse de la mairie");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/resume/", { projectId: 4 }, { note: null });
  });

  it("says in French that a project is already on hold", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "PROJECT_ON_HOLD", "on hold"));
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Mettre en attente");
    const form = dialog(wrapper, "En attente de quoi ?");
    await form.get("textarea").setValue("Budget");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(form.text()).toContain("Ce projet est déjà en attente");
  });

  it("lists the projects on hold", async () => {
    await mountPage("?q=état:en-attente");
    expect(asked()).toMatchObject({ view: "waiting" });
  });

  it("asks an objection's reason before sending it", async () => {
    serve([{ ...PROJECT, validations: [VALIDATION] }]);
    const card = (await mountPage()).get('[data-project="4"]');

    await card.get('input[type="radio"][value="objection"]').setValue(true);
    expect(card.text()).toContain("Raison de l'objection (obligatoire)");
    const send = card.findAll("button").find((b) => b.text() === "Répondre")!;
    expect(send.attributes("disabled")).toBeDefined();
    await card.get("section textarea").setValue("Trop tôt.");
    expect(send.attributes("disabled")).toBeUndefined();
    await card.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/projects/{projectId}/validations/{validationId}/answer/",
      { projectId: 4, validationId: 7 },
      { choice: "objection", comment: "Trop tôt." },
    );
  });

  it("shows how an open validation is counted", async () => {
    serve([{ ...PROJECT, validations: [VALIDATION] }]);
    const card = (await mountPage()).get('[data-project="4"]');
    expect(card.text()).toContain("Se clôt d'elle-même après cette date ou dès que tous les admins ont répondu.");
    expect(card.text()).toContain("au moins deux tiers des votes");
    expect(card.text()).toContain("0 pour, 1 contre");
  });

  it("lets the lead close a validation now, its conclusion optional", async () => {
    serve([{ ...PROJECT, lead: ADA, validations: [VALIDATION] }]);
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Clore maintenant…");
    const form = dialog(wrapper, "Conclusion (facultative)");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/projects/{projectId}/validations/{validationId}/close/",
      { projectId: 4, validationId: 7 },
      { conclusion: null },
    );
    expect(wrapper.text()).toContain("Validation close et comptée");
  });

  it("shows the frame and lets the lead conclude a validation closed without a conclusion", async () => {
    const adopted = { ...VALIDATION, closed_at: "2027-01-16T09:00:00+00:00", outcome: "adopted" as const };
    serve([{ ...PROJECT, lead: ADA, validations: [adopted], frame_id: 7 }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-project="4"]');
    expect(card.get("[data-project-frame]").text()).toContain("Cadre validé");
    expect(card.get("[data-project-frame]").text()).toContain("Une journée le 12 avril.");
    expect(card.text()).toContain("Validée");
    expect(card.text()).toContain("close d'elle-même");

    await click(card, "Écrire la conclusion…");
    const form = dialog(wrapper, "Conclure la validation");
    await form.get("textarea").setValue("On part sur le 12 avril.");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/projects/{projectId}/validations/{validationId}/conclusion/",
      { projectId: 4, validationId: 7 },
      { conclusion: "On part sur le 12 avril." },
    );
  });

  it("lets the lead close a consultation with a conclusion", async () => {
    serve([{ ...PROJECT, lead: ADA, validations: [{ ...VALIDATION, kind: "consultation" }] }]);
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Clore la demande…");
    const form = dialog(wrapper, "Conclusion");
    await form.get("textarea").setValue("Adopté.");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/projects/{projectId}/validations/{validationId}/close/",
      { projectId: 4, validationId: 7 },
      { conclusion: "Adopté." },
    );
  });

  it("says in French that a validation is already open", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "PROJECT_VALIDATION_OPEN", "open"));
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Demander un avis…");
    const form = dialog(wrapper, "Type de demande");
    await form.get("textarea").setValue("Recap");
    await form.get('input[type="date"]').setValue("2099-01-15");
    await form.get("form").trigger("submit");
    await flushPromises();
    expect(form.text()).toContain("Une demande d'avis est déjà ouverte sur ce projet");
  });

  it("lists the projects awaiting the caller's answer", async () => {
    const wrapper = await mountPage("?q=état:à-valider");
    expect(asked()).toMatchObject({ view: "to_answer" });
    expect(wrapper.text()).toContain("À valider (1)");
  });

  it("folds the past requests, with their conclusions", async () => {
    const closed = { ...VALIDATION, closed_at: "2027-01-16T09:00:00+00:00", closed_by: BOB, conclusion: "Reporté." };
    serve([{ ...PROJECT, validations: [closed] }]);
    const card = (await mountPage()).get('[data-project="4"]');
    expect(card.text()).toContain("Demandes passées (1)");
    expect(card.text()).toContain("Reporté.");
    expect(card.text()).toContain("Demander un avis…");
  });

  it("says a request closed with its project's end, and concludes nothing once it ended", async () => {
    const ended = { ...VALIDATION, closed_at: "2026-12-22T09:30:00+00:00", closed_by: ADA };
    const counted = { ...VALIDATION, id: 8, closed_at: "2026-12-20T09:00:00+00:00", outcome: "rejected" as const };
    serve([{ ...ENDED, validations: [counted, ended] }]);
    const card = (await mountPage()).get('[data-project="5"]');
    expect(card.text()).toContain("Close avec la fin du projet, sans décompte");
    expect(card.text()).toContain("Rejetée");
    expect(card.findAll("button").some((each) => each.text() === "Écrire la conclusion…")).toBe(false);
  });

  it("creates a task linked to the project, and lists those there are", async () => {
    serve([{ ...PROJECT, tasks: [{ id: 3, title: "Salon", status: "done", assignee: ADA, done_by: ADA }] }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-project="4"]');
    expect(card.text()).toContain("Faite par Ada");
    expect(card.get('a[href="/admin/todo/?tache=3"]').text()).toBe("Salon");

    const field = card.get('input[placeholder^="Nouvelle tâche"]');
    await field.setValue("Demander le devis");
    (field.element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/todos/", {}, { title: "Demander le devis", take: false, project_id: 4 });
    expect(wrapper.text()).toContain("Tâche « Demander le devis » créée dans la todo");
    expect((field.element as HTMLInputElement).value).toBe("");
  });
});

describe("the projects' statistics", () => {
  it("shows a year's figures in all and by type", async () => {
    const wrapper = (await mountAdmin(ROUTES, "/admin/projets/statistiques/")).wrapper;
    expect(wrapper.text()).toContain("projets ouverts en 2026");
    expect(wrapper.text()).toContain("40 j");
    const rows = wrapper.findAll("tbody tr").map((row) => row.findAll("th, td").map((cell) => cell.text()));
    expect(rows).toEqual([
      ["Événement", "3", "2", "1", "40 j", "3 sur 4"],
      ["Vie du club", "0", "0", "0", "—", "—"],
    ]);
  });

  it("asks for the year chosen", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/projets/statistiques/");
    await wrapper.get("select").setValue("2025");
    await flushPromises();
    expect(router.currentRoute.value.query.annee).toBe("2025");
    expect(apiGet).toHaveBeenLastCalledWith("/projects/stats/", {}, { year: 2025 });
  });
});
