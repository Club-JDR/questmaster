import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import {
  answerTally,
  idleText,
  openTasks,
  tasksMet,
  taskStatus,
  timeline,
  logAuthor,
  logText,
  projectError,
  type Project,
  type ProjectTask,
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
const FIGURES = {
  opened: 3,
  finished: 2,
  dropped: 1,
  median_days: 40,
  tasks_due: 4,
  tasks_met: 3,
  deadlines_due: 2,
  deadlines_met: 1,
};
const task = (id: number, values: Partial<ProjectTask> = {}): ProjectTask => ({
  id,
  title: `Tâche ${id}`,
  after: [],
  blocked: false,
  status: "unassigned",
  due_on: null,
  assignee: null,
  done_by: null,
  done_at: null,
  ...values,
});
const STATS = {
  year: 2026,
  years: [2026, 2025],
  total: FIGURES,
  kinds: [
    { kind: EVENT, ...FIGURES },
    {
      kind: TOOL,
      opened: 0,
      finished: 0,
      dropped: 0,
      median_days: null,
      tasks_due: 0,
      tasks_met: 0,
      deadlines_due: 0,
      deadlines_met: 0,
    },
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
    expect(logText(entry("reminded_soon", "2027-04-12"), people)).toBe("a rappelé dans le post l'échéance du 12 avril 2027");
    expect(logText(entry("due_set", "2027-04-12"), people)).toBe("a fixé l'échéance au 12 avril 2027");
    expect(logText(entry("due_removed"), people)).toBe("a retiré l'échéance");
    expect(logAuthor({ ...entry("reminded_idle", "21"), user: null })).toBe("QuestMaster");
    expect(logAuthor({ ...entry("dropped"), user: null })).toBe("Ancien membre");
  });

  it("words a linked task and the tasks done in time", () => {
    const taken = task(1, { status: "taken", assignee: ADA });
    expect(taskStatus(taken)).toBe("Prise par Ada");
    expect(taskStatus({ ...taken, status: "done", done_by: BOB })).toBe("Faite par Bob");
    expect(taskStatus(task(1))).toBe("À prendre");
    expect(logText(entry("task_added", "Devis"), people)).toBe("a créé la tâche liée « Devis »");
    expect(logText(entry("task_done", "Devis"), people)).toBe("a terminé la tâche liée « Devis »");
    expect(logText(entry("task_late", "Devis"), people)).toBe("a signalé que la tâche liée « Devis » a dépassé sa date limite");
    expect(logAuthor({ ...entry("task_late", "Devis"), user: null })).toBe("QuestMaster");
    expect(tasksMet(FIGURES)).toBe("3 sur 4");
    expect(tasksMet({ ...FIGURES, tasks_due: 0 })).toBe("—");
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
    expect(card.get('[data-timeline="deadline"]').text()).toContain("Échéance du projet"); // on its timeline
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

  it("changes an open project, never its status", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier le projet");
    expect(edition.get<HTMLInputElement>('input[type="date"]').element.value).toBe("2027-04-12");
    expect(edition.findAll("select")).toHaveLength(2); // the type and the person in charge
    await edition.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/projects/{projectId}/", { projectId: 4 }, {
      title: "Convention",
      kind_id: EVENT.id,
      lead_id: BOB.id,
      due_on: "2027-04-12",
      idle_days: 21,
    });
  });

  it("follows a project", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Suivre");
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

  it("lists the tasks to do, the late ones first, and folds those past five", async () => {
    const tasks = [
      task(1, { title: "Affiche", due_on: "2099-02-05", assignee: ADA, status: "taken" }),
      task(2, { title: "Devis", due_on: "2020-01-10" }),
      task(3, { title: "Recruter" }),
      task(4, { title: "Salle", due_on: "2099-01-15" }),
      task(5, { title: "Badges" }),
      task(6, { title: "Goodies" }),
      task(7, { title: "Fait", status: "done", done_by: BOB, done_at: "2026-12-02T10:00:00+00:00" }),
    ];
    serve([{ ...PROJECT, tasks }]);
    const card = (await mountPage()).get('[data-project="4"]');

    const shown = card.findAll("[data-project-task] a").map((link) => link.text());
    expect(shown).toEqual(["Devis", "Salle", "Affiche", "Recruter", "Badges"]);
    expect(card.findAll("[data-project-task]")[0]!.text()).toContain(", dépassée");
    expect(card.text()).toContain("(6 à faire)");
    expect(card.text()).toContain("1 tâche faite, sur la frise des échéances.");
    await click(card, "Voir les 1 autres");
    expect(card.findAll("[data-project-task]")).toHaveLength(6);
  });

  it("puts the tasks on the timeline, by their day or the day they were done", () => {
    const tasks = [
      task(1, { title: "Daté fait", due_on: "2026-12-20", status: "done", done_at: "2026-12-22T10:00:00+00:00" }),
      task(2, { title: "Sans date fait", status: "done", done_at: "2026-12-01T22:30:00+00:00" }),
      task(3, { title: "Sans date" }),
      task(4, { title: "En retard", due_on: "2026-12-27" }),
      task(5, { title: "Plus tard", due_on: "2027-01-10" }),
    ];
    const points = timeline({ ...PROJECT, tasks }, "2026-12-28");
    expect(points.map((point) => [point.day, point.kind, point.title])).toEqual([
      ["2026-12-01", "done", "Sans date fait"],
      ["2026-12-20", "done", "Daté fait"],
      ["2026-12-27", "late", "En retard"],
      ["2026-12-28", "today", "Aujourd'hui"],
      ["2027-01-10", "todo", "Plus tard"],
      ["2027-04-12", "deadline", "Échéance du projet"],
    ]);
    expect(timeline({ ...ENDED, tasks: [], due_on: null }, "2026-12-28")).toEqual([]);
    expect(openTasks({ ...PROJECT, tasks }, "2026-12-28").map((each) => each.title)).toEqual([
      "En retard",
      "Plus tard",
      "Sans date",
    ]);
  });

  it("finishes a project with its tasks still open, unless unticked", async () => {
    serve([{ ...PROJECT, tasks: [task(1), task(2)] }]);
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Terminer");
    const end = dialog(wrapper, "Terminer le projet");
    expect(end.text()).toContain("Terminer aussi ses 2 tâches encore ouvertes dans la todo");
    await end.get('input[type="checkbox"]').setValue(false);
    await end.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/projects/{projectId}/finish/", { projectId: 4 }, {
      note: null,
      finish_tasks: false,
    });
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

  it("places an undated task waiting on others right after the last of them", () => {
    const tasks = [
      task(1, { title: "Devis", due_on: "2027-01-05" }),
      task(2, { title: "Salle", due_on: "2027-01-08" }),
      task(3, { title: "Affiche", after: [1, 2], blocked: true }),
      task(4, { title: "Tirage", after: [3], blocked: true }),
      task(5, { title: "Libre", after: [6], blocked: true }),
      task(6, { title: "Sans date" }),
    ];
    const points = timeline({ ...PROJECT, tasks }, "2026-12-28").filter((point) => point.key.startsWith("task-"));
    expect(points.map((point) => [point.day, point.kind, point.title, point.note])).toEqual([
      ["2027-01-05", "todo", "Devis", undefined],
      ["2027-01-08", "todo", "Salle", undefined],
      ["2027-01-08", "after", "Affiche", "après « Devis » et « Salle »"],
      ["2027-01-08", "after", "Tirage", "après « Affiche »"],
    ]);
  });

  it("makes a new task wait on others, and says what each one waits on", async () => {
    const tasks = [task(1, { title: "Devis" }), task(2, { title: "Affiche", after: [1], blocked: true })];
    serve([{ ...PROJECT, tasks }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-project="4"]');
    expect(card.get("[data-task-waiting]").text()).toBe("après « Devis »");

    await click(card, "Nouvelle tâche liée");
    const field = card.get('input[placeholder^="Nouvelle tâche"]');
    await field.setValue("Tirage");
    const boxes = card.findAll("[data-task-after] input");
    expect(boxes.map((box) => box.element.parentElement!.textContent!.trim())).toEqual(["Devis", "Affiche"]);
    await boxes[1]!.setValue(true);
    await card.get('input[type="checkbox"]').setValue(true);
    (field.element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toMatchObject({ after: [2], in_channel: true });
    expect(wrapper.text()).toContain("postée dans #admin-todo une fois les tâches attendues faites.");
  });

  it("creates a task linked to the project, and lists those there are", async () => {
    serve([{ ...PROJECT, tasks: [task(3, { title: "Salon", status: "taken", assignee: ADA })] }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-project="4"]');
    expect(card.text()).toContain("Prise par Ada");
    expect(card.get('a[href="/admin/todo/?tache=3"]').text()).toBe("Salon");

    expect(card.find('input[placeholder^="Nouvelle tâche"]').exists()).toBe(false); // folded behind its « + »
    await click(card, "Nouvelle tâche liée");
    const field = card.get('input[placeholder^="Nouvelle tâche"]');
    await field.setValue("Demander le devis");
    await card.get('input[type="date"]').setValue("2027-01-20");
    (field.element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/todos/", {}, {
      title: "Demander le devis",
      due_on: "2027-01-20",
      take: false,
      project_id: 4,
      move_deadline: false,
      in_channel: false,
      after: [],
    });
    expect(wrapper.text()).toContain("Tâche « Demander le devis » créée dans la todo, rappelée dans le post du projet.");
    expect((field.element as HTMLInputElement).value).toBe("");

    await card.get('input[type="checkbox"]').setValue(true);
    await field.setValue("Réserver la salle");
    (field.element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toMatchObject({ in_channel: true });
    expect(wrapper.text()).toContain("Tâche « Réserver la salle » créée dans la todo, postée dans #admin-todo.");
  });

  it("says a task due after the deadline moves it, and asks so", async () => {
    const card = (await mountPage()).get('[data-project="4"]');
    await click(card, "Nouvelle tâche liée");
    const field = card.get('input[placeholder^="Nouvelle tâche"]');
    await field.setValue("Bilan");
    await card.get('input[type="date"]').setValue("2027-04-20");
    expect(card.get("[data-past-deadline]").text()).toContain("décale l'échéance au 20 avril 2027");
    expect(card.get('button[type="submit"]').text()).toBe("Créer et décaler l'échéance");
    (field.element as HTMLInputElement).form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend.mock.calls.at(-1)![3]).toMatchObject({ due_on: "2027-04-20", move_deadline: true });
    expect(card.find("[data-past-deadline]").exists()).toBe(false); // the form emptied
  });

  it("keeps the deadline after the day of its open tasks", async () => {
    serve([{ ...PROJECT, tasks: [task(3, { title: "Salle", due_on: "2027-03-01" })] }]);
    const wrapper = await mountPage();
    await click(wrapper.get('[data-project="4"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier le projet");
    await edition.get('input[type="date"]').setValue("2027-02-15");
    expect(edition.get("[data-deadline-held]").text()).toContain("« Salle » est prévue le 1 mars 2027");
    apiSend.mockClear();
    await edition.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).not.toHaveBeenCalledWith("patch", expect.anything(), expect.anything(), expect.anything());
  });

  it("words a deadline refused for a task, with its day", () => {
    const refused = new ApiError(409, "PROJECT_DEADLINE_BEFORE_TASK", "x", { due_on: "2027-03-01", title: "Salle" });
    expect(projectError(refused)).toBe(
      "La tâche « Salle » est prévue le 1 mars 2027 : choisissez une échéance après, ou avancez d'abord la tâche dans la todo.",
    );
    expect(projectError(new ApiError(409, "TASK_AFTER_DEADLINE", "x", { due_on: "2027-04-12" }))).toContain(
      "après l'échéance du projet, le 12 avril 2027",
    );
  });
});

describe("the projects' statistics", () => {
  it("shows a year's figures in all and by type", async () => {
    const wrapper = (await mountAdmin(ROUTES, "/admin/projets/statistiques/")).wrapper;
    expect(wrapper.text()).toContain("projets ouverts en 2026");
    expect(wrapper.text()).toContain("40 j");
    const rows = wrapper.findAll("tbody tr").map((row) => row.findAll("th, td").map((cell) => cell.text()));
    expect(rows).toEqual([
      ["Événement", "3", "2", "1", "40 j", "3 sur 4", "1 sur 2"],
      ["Vie du club", "0", "0", "0", "—", "—", "—"],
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
