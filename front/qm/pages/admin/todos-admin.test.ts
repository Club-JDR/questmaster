import { enableAutoUnmount, flushPromises, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { dueTiming, idleText, isPicture, logAuthor, logText, type Todo, type TodoLogEntry } from "../../admin/todos";
import { TODO_TOUR } from "../../tours";
import { mountAdmin } from "./testing";
import TodosAdminPage from "./TodosAdminPage.vue";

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

// A page left mounted would refresh itself during the next tests.
enableAutoUnmount(afterEach);

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/todo/", component: TodosAdminPage, meta: { admin: { permission: null } } },
];
const ADA = { id: "111111111111111111", name: "Ada", avatar: "/a.webp" };
const BOB = { id: "222222222222222222", name: "Bob", avatar: "/b.webp" };

const entry = (action: string, detail: string | null = null): TodoLogEntry =>
  ({ id: 1, user: ADA, action, detail, created_at: "2027-12-05T21:30:00+00:00" }) as TodoLogEntry;

const TASK: Todo = {
  id: 7,
  title: "Archiver les salons",
  body: null,
  source: "manual",
  links: [],
  origin_author: null,
  button: null,
  asked_system: null,
  can_reply: false,
  asks_gm_role: false,
  sanction_url: null,
  infractions: [],
  status: "unassigned",
  due_on: "2099-01-15",
  in_channel: true,
  project_id: null,
  after: [],
  blocked: false,
  created_at: "2027-12-05T21:30:00+00:00",
  created_by: BOB,
  changed_at: "2027-12-05T21:30:00+00:00",
  assignee: null,
  done_at: null,
  done_by: null,
  steps: [
    { id: 31, label: "Lister", done: true },
    { id: 32, label: "Archiver", done: false },
  ],
  log: [{ ...entry("created"), user: BOB }],
};
const CLUB_GIF = "/static/img/todo-done.gif";
const REPLY = { text: "Et voilà !", gif_url: null, gif: null };
const REQUEST: Todo = { ...TASK, source: "message", origin_author: "Loup", can_reply: true, steps: [] };
const COUNTS = { open: 2, unassigned: 1, mine: 1, reports: 0, done: 4, finishers: [{ user: BOB, count: 4 }] };

/** The API answering with these tasks; `alone` is the one asked by its id. */
function serve(tasks: Todo[], alone?: Todo, reply: object = REPLY): void {
  apiGet.mockImplementation((path: string) => {
    if (path === "/todos/counts/") return Promise.resolve(COUNTS);
    if (path === "/todos/reply/") return Promise.resolve(reply);
    if (path === "/todos/") return Promise.resolve({ items: tasks, total: tasks.length, page: 1, per_page: 25, pages: 1 });
    return alone ? Promise.resolve(alone) : Promise.reject(new ApiError(404, "NOT_FOUND", "gone"));
  });
}

const mountPage = async (query = "") => (await mountAdmin(ROUTES, `/admin/todo/${query}`)).wrapper;
/** The page, or a part of it. */
type Scope = Pick<VueWrapper, "findAll">;
const button = (scope: Scope, text: string) =>
  scope.findAll("button").find((each) => each.text() === text)!;
async function click(scope: Scope, text: string): Promise<void> {
  await button(scope, text).trigger("click");
  await flushPromises();
}
const dialog = (wrapper: VueWrapper, text: string) => wrapper.findAll("dialog").find((each) => each.text().includes(text))!;
/** The query of the last list asked for. */
const asked = () => apiGet.mock.calls.filter(([path]) => path === "/todos/").at(-1)![2];

beforeEach(() => {
  serve([TASK]);
  apiSend.mockResolvedValue({});
});
afterEach(() => vi.resetAllMocks());

describe("the guided tour", () => {
  // The E2E stack holds no task to point at (a seeded one would upset the Discord journeys).
  it("finds every element it points at on a page with a task", async () => {
    serve([TASK]);
    const wrapper = await mountPage();
    for (const step of TODO_TOUR.filter((step) => step.target)) {
      expect(wrapper.find(`[data-tour="${step.target}"]`).exists(), step.title).toBe(true);
    }
  });
});

describe("the words of a task", () => {
  it("says a deadline by the day in Paris", () => {
    const night = "2027-12-05T23:30:00Z"; // already the 6th in Paris
    expect(dueTiming("2027-12-04", night)).toEqual({ text: "en retard de 2 j", tone: "late" });
    expect(dueTiming("2027-12-06", night)).toEqual({ text: "pour aujourd'hui", tone: "soon" });
    expect(dueTiming("2027-12-07", night)).toEqual({ text: "pour demain", tone: "soon" });
    expect(dueTiming("2027-12-20", night).tone).toBe("");
  });

  it("points at an undated task nobody touched for a week", () => {
    const undated = { ...TASK, due_on: null };
    expect(idleText(undated, "2027-12-13T10:00:00Z")).toBe("sans changement depuis 8 j");
    expect(idleText(undated, "2027-12-08T10:00:00Z")).toBeNull();
    expect(idleText(TASK, "2027-12-13T10:00:00Z")).toBeNull();
  });

  it("words the log", () => {
    expect(logText(entry("finished"))).toBe("a terminé la tâche");
    expect(logText(entry("finished", "2"))).toBe("a terminé la tâche (2 sous-tâches non cochées)");
    expect(logText(entry("due_set", "2027-12-21"))).toContain("21 décembre 2027");
    expect(logText(entry("reminded", "late"))).toContain("dépassée");
    expect(logText(entry("alerted", "3"))).toBe("signale 3 tâches Discord en échec");
    expect(logText(entry("departed"))).toContain("quitté le serveur");
    expect(logText(entry("returned"))).toContain("revenue sur le serveur");
    expect(logAuthor({ ...entry("departed"), user: null })).toBe("QuestMaster");
    expect(logAuthor({ ...entry("reply_failed"), user: null })).toBe("QuestMaster");
    expect(logAuthor({ ...entry("reported"), user: null })).toBe("Ancien membre");
  });
});

it("tells a picture from a page", () => {
  expect(isPicture("https://exemple.org/a.GIF?width=2")).toBe(true);
  expect(isPicture("https://tenor.com/view/dragon-gif-123")).toBe(false);
});

describe("the answer to a member", () => {
  const replyForm = (wrapper: VueWrapper) => dialog(wrapper, "Terminer et répondre à Loup");

  it("is proposed when finishing, as the admin usually writes it", async () => {
    serve([REQUEST]);
    const wrapper = await mountPage();
    expect(wrapper.get('[data-todo="7"]').text()).toContain("Message Discord de Loup");
    await click(wrapper.get('[data-todo="7"]'), "Terminer");
    const form = replyForm(wrapper);
    expect(form.get<HTMLTextAreaElement>("textarea").element.value).toBe("Et voilà !");

    await form.get("form.space-y-3").trigger("submit");
    await flushPromises();

    const reply = { text: "Et voilà !", gif: false };
    expect(apiSend).toHaveBeenCalledWith("post", "/todos/{todoId}/finish/", { todoId: 7 }, { force: true, reply });
    expect(wrapper.text()).toContain("le bot répond à Loup");
  });

  it("may be left out, or just the club's GIF", async () => {
    serve([REQUEST], undefined, { text: null, gif_url: null, gif: CLUB_GIF });
    const wrapper = await mountPage();
    await click(wrapper.get('[data-todo="7"]'), "Terminer");
    const form = replyForm(wrapper);
    expect(form.text()).toContain("le GIF du club");
    expect(form.get("details img").attributes("src")).toBe(CLUB_GIF);
    const [, gif] = form.findAll('input[type="checkbox"]');
    await gif!.setValue(false);
    expect(form.text()).toContain("rien ne sera envoyé");
    await gif!.setValue(true);
    await form.get("form.space-y-3").trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toEqual({ force: true, reply: { text: null, gif: true } });

    await click(wrapper.get('[data-todo="7"]'), "Terminer");
    await form.get('input[type="checkbox"]').setValue(false);
    await form.get("form.space-y-3").trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toEqual({ force: true });
  });

  it("is set once for all, and said in French when refused", async () => {
    const wrapper = await mountPage();
    await click(wrapper, "Régler ma réponse");
    const form = dialog(wrapper, "Chaque admin règle la sienne");
    await form.get('input[type="url"]').setValue("https://tenor.com/view/x");
    expect(form.get('a[target="_blank"]').attributes("href")).toBe("https://tenor.com/view/x");
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "Bad url."));
    await form.get("form.space-y-3").trigger("submit");
    await flushPromises();
    expect(form.get('[role="alert"]').text()).toContain("https://");

    await form.get("form.space-y-3").trigger("submit");
    await flushPromises();
    const saved = { text: "Et voilà !", gif_url: "https://tenor.com/view/x" };
    expect(apiSend).toHaveBeenLastCalledWith("put", "/todos/reply/", {}, saved);
    expect(wrapper.text()).toContain("Votre réponse est enregistrée.");
  });

  it("is not opened empty when it could not be loaded", async () => {
    apiGet.mockImplementation((path: string) =>
      path === "/todos/counts/" ? Promise.resolve(COUNTS) : Promise.reject(new ApiError(500, "X", "x")),
    );
    const wrapper = await mountPage();
    await click(wrapper, "Régler ma réponse");
    expect(wrapper.text()).toContain("Impossible de charger votre réponse.");
  });
});

describe("the admins' todo", () => {
  it("links a report to what it is about", async () => {
    const links: Todo["links"] = [
      { kind: "game", url: "/annonces/x/" },
      { kind: "channel", url: "https://discord.com/channels/1/2" },
    ];
    serve([{ ...TASK, source: "report", links }]);
    const list = (await mountPage()).get('ul[aria-label^="Liens"]');
    expect(list.findAll("a").map((link) => [link.text(), link.attributes("href")])).toEqual([
      ["Voir l'annonce", "/annonces/x/"],
      ["Ouvrir le salon", "https://discord.com/channels/1/2"],
    ]);
  });

  it("groups the tasks, those to be taken first", async () => {
    serve([TASK, { ...TASK, id: 8, title: "Répondre", status: "taken", assignee: ADA }]);
    const wrapper = await mountPage();

    expect(wrapper.findAll("section > h2").map((title) => title.text())).toEqual(["À prendre", "En cours"]);
    expect(wrapper.get('[data-todo="7"]').text()).toContain("Sous-tâches : 1 sur 2");
    expect(wrapper.get('[data-todo="8"]').text()).toContain("Vous");
    expect(button(wrapper, "À traiter (2)")).toBeDefined();
  });

  it("asks the API for what the search says", async () => {
    await mountPage("?q=état:faites par:Bob salons");
    expect(asked()).toMatchObject({ view: "done", done_by: BOB.id, search: "salons" });
  });

  it("still lists the tasks without the counts", async () => {
    apiGet.mockImplementation((path: string) =>
      path === "/todos/"
        ? Promise.resolve({ items: [TASK], total: 1, page: 1, per_page: 25, pages: 1 })
        : Promise.reject(new ApiError(500, "X", "x")),
    );
    expect((await mountPage()).text()).toContain(TASK.title);
  });

  it("takes a task, or takes it over from someone else", async () => {
    serve([TASK, { ...TASK, id: 8, status: "taken", assignee: BOB }]);
    const wrapper = await mountPage();

    await click(wrapper.get('[data-todo="7"]'), "Prendre");
    expect(apiSend).toHaveBeenLastCalledWith("post", "/todos/{todoId}/take/", { todoId: 7 }, { take_over: false });
    expect(wrapper.text()).toContain("Vous prenez « Archiver les salons ».");
    await click(wrapper.get('[data-todo="8"]'), "Reprendre");
    expect(apiSend).toHaveBeenLastCalledWith("post", "/todos/{todoId}/take/", { todoId: 8 }, { take_over: true });
  });

  it("says in French that someone was faster, and shows the list as it now is", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "TODO_ALREADY_TAKEN", "Already taken."));
    const wrapper = await mountPage();
    serve([{ ...TASK, status: "taken", assignee: BOB }]);

    await click(wrapper.get('[data-todo="7"]'), "Prendre");

    expect(wrapper.text()).toContain("Quelqu'un d'autre vient de prendre cette tâche.");
    expect(wrapper.text()).not.toContain("Already taken");
    expect(button(wrapper.get('[data-todo="7"]'), "Reprendre")).toBeDefined();
  });

  it("recalls the subtasks left before finishing", async () => {
    const wrapper = await mountPage();
    await click(wrapper.get('[data-todo="7"]'), "Terminer");
    expect(apiSend).not.toHaveBeenCalled();
    const recall = dialog(wrapper, "Il reste des sous-tâches");
    expect(recall.findAll("li").map((step) => step.text())).toEqual(["Archiver"]);

    expect(recall.text()).toContain("Terminer quand même");
    await recall.get("form.space-y-3").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/todos/{todoId}/finish/", { todoId: 7 }, { force: true });
  });

  it("ticks a subtask in place; a refused tick comes back", async () => {
    const wrapper = await mountPage();
    const boxes = wrapper.get('[data-todo="7"]').findAll<HTMLInputElement>('input[type="checkbox"]');
    apiSend.mockRejectedValue(new ApiError(500, "X", "x"));

    await boxes[1]!.setValue(true);
    await flushPromises();

    const path = "/todos/{todoId}/steps/{stepId}/";
    expect(apiSend).toHaveBeenCalledWith("patch", path, { todoId: 7, stepId: 32 }, { done: true });
    expect(boxes[1]!.element.checked).toBe(false);
  });

  it("adds a subtask without unfolding the task", async () => {
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    expect(card.find('input[aria-label="Nouvelle sous-tâche"]').exists()).toBe(false);
    await click(card, "Sous-tâche");
    const field = card.get<HTMLInputElement>('input[aria-label="Nouvelle sous-tâche"]');
    await field.setValue(" Trier ");
    await field.element.form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/todos/{todoId}/steps/", { todoId: 7 }, { label: "Trier" });
    expect(card.find('ol[aria-label^="Journal de"]').exists()).toBe(false);
    await field.trigger("keydown", { key: "Escape" });
    expect(card.find('input[aria-label="Nouvelle sous-tâche"]').exists()).toBe(false);
  });

  it("rewords a subtask in place; Escape leaves it as it was", async () => {
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    await card.get('button[aria-label="Modifier la sous-tâche Archiver"]').trigger("click");
    const field = card.get<HTMLInputElement>('input[aria-label="Nouveau libellé de la sous-tâche Archiver"]');
    expect(field.element.value).toBe("Archiver");
    await field.trigger("keydown", { key: "Escape" });
    expect(card.find('input[aria-label^="Nouveau libellé"]').exists()).toBe(false);

    await card.get('button[aria-label="Modifier la sous-tâche Archiver"]').trigger("click");
    const wording = card.get<HTMLInputElement>('input[aria-label^="Nouveau libellé"]');
    await wording.setValue(" Archiver les salons ");
    await wording.element.form!.dispatchEvent(new Event("submit"));
    await flushPromises();

    const path = "/todos/{todoId}/steps/{stepId}/";
    expect(apiSend).toHaveBeenCalledExactlyOnceWith("patch", path, { todoId: 7, stepId: 32 }, { label: "Archiver les salons" });
    expect(wrapper.text()).toContain("Sous-tâche modifiée.");
    expect(card.find('input[aria-label^="Nouveau libellé"]').exists()).toBe(false);
  });

  it("says a project's task is out of #admin-todo, and posts it there if asked", async () => {
    const links: Todo["links"] = [{ kind: "project", url: "/admin/projets/?projet=4" }];
    serve([{ ...TASK, links, in_channel: false }, { ...TASK, id: 8 }]);
    const wrapper = await mountPage();
    expect(wrapper.get('[data-todo="7"] [data-todo-out]').text()).toBe("Hors de #admin-todo");
    expect(wrapper.find('[data-todo="8"] [data-todo-out]').exists()).toBe(false);

    await click(wrapper.get('[data-todo="7"]'), "Modifier");
    const form = dialog(wrapper, "Modifier la tâche").get("form");
    const box = form.get<HTMLInputElement>('input[type="checkbox"]');
    expect(box.element.checked).toBe(false);
    await box.setValue(true);
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toMatchObject({ in_channel: true });

    await click(wrapper.get('[data-todo="8"]'), "Modifier");
    expect(dialog(wrapper, "Modifier la tâche").find('input[type="checkbox"]').exists()).toBe(false);
  });

  it("says what a project's task waits on, changes it, and confirms finishing it before", async () => {
    const links: Todo["links"] = [{ kind: "project", url: "/admin/projets/?projet=4" }];
    const after = [
      { id: 5, title: "Devis", done: false },
      { id: 6, title: "Salle", done: true },
    ];
    const waiting = { ...TASK, steps: [], links, project_id: 4, after, blocked: true };
    // Its project, for « Après… »: its other open tasks.
    const project = { tasks: [5, 9, 7].map((id) => ({ id, title: { 5: "Devis", 9: "Tirage", 7: "Moi" }[id], done_at: null })) };
    serve([waiting], project as unknown as Todo);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    expect(card.get("[data-todo-waiting]").text()).toBe("Après « Devis »");

    await click(card, "Modifier");
    await flushPromises();
    const form = dialog(wrapper, "Modifier la tâche").get("form");
    const boxes = form.findAll<HTMLInputElement>("[data-todo-after] input");
    expect(boxes.map((box) => [box.element.parentElement!.textContent!.trim(), box.element.checked])).toEqual([
      ["Devis", true],
      ["Tirage", false],
      ["Salle", true],
    ]);
    await boxes[0]!.setValue(false);
    await boxes[1]!.setValue(true);
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)![3]).toMatchObject({ after: [6, 9] });

    await click(wrapper.get('[data-todo="7"]'), "Terminer");
    const finish = dialog(wrapper, "Elle attend d'autres tâches");
    expect(finish.get("[data-finish-waiting]").text()).toContain("Devis");
    expect(finish.get("[data-finish-waiting]").text()).not.toContain("Salle");
    await finish.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls.at(-1)!.slice(1, 4)).toEqual(["/todos/{todoId}/finish/", { todoId: 7 }, { force: true }]);
  });

  it("unfolds a task's details and log from its foot, and folds them again", async () => {
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    const toggle = card.get("[data-details-toggle]");
    expect(toggle.attributes("aria-expanded")).toBe("false");
    await toggle.trigger("click");
    await flushPromises();
    expect(toggle.attributes("aria-expanded")).toBe("true");
    expect(card.find('ol[aria-label^="Journal de"]').exists()).toBe(true);
    await toggle.trigger("click");
    await flushPromises();
    expect(card.find('ol[aria-label^="Journal de"]').exists()).toBe(false);
  });

  it("comments without taking, and empties the field once sent", async () => {
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    await click(card, "Commenter");
    const field = card.get<HTMLInputElement>('input[aria-label^="Commentaire"]');
    await field.setValue(" Vu ");
    await card.findAll("form").at(-1)!.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/todos/{todoId}/comments/", { todoId: 7 }, { message: "Vu" });
    expect(field.element.value).toBe("");
  });

  it("creates a task with its subtasks, one per line", async () => {
    const wrapper = await mountPage();
    await click(wrapper, "Nouvelle tâche");
    const form = dialog(wrapper, "Nouvelle tâche").get("form.space-y-3");
    await form.get("input.input").setValue("Préparer la convention");
    await form.get("textarea").setValue("Salle\n\n Affiches ");
    await form.get('input[type="checkbox"]').setValue(true);
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/todos/", {}, {
      title: "Préparer la convention",
      due_on: null,
      steps: ["Salle", "Affiches"],
      take: true,
      move_deadline: false,
      in_channel: true,
      after: [],
    });
  });

  it("changes a task, and keeps the form open when refused", async () => {
    const wrapper = await mountPage("?tache=7");
    await click(wrapper.get('[data-todo="7"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier la tâche");
    apiSend.mockRejectedValue(new ApiError(409, "TODO_DONE", "Finished."));
    await edition.get('input[type="date"]').setValue("");
    await edition.get("form.space-y-3").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/todos/{todoId}/", { todoId: 7 }, {
      title: TASK.title,
      due_on: null,
      move_deadline: false,
    });
    expect(edition.get('[role="alert"]').text()).toContain("vient d'être terminée");
  });

  it("offers to move its project's deadline when its day falls after it", async () => {
    const wrapper = await mountPage("?tache=7");
    await click(wrapper.get('[data-todo="7"]'), "Modifier");
    const edition = dialog(wrapper, "Modifier la tâche");
    apiSend.mockRejectedValueOnce(new ApiError(409, "TASK_AFTER_DEADLINE", "Late.", { due_on: "2027-03-01" }));
    await edition.get('input[type="date"]').setValue("2027-03-10");
    await edition.get("form.space-y-3").trigger("submit");
    await flushPromises();
    expect(edition.get('[role="alert"]').text()).toContain("après l'échéance de son projet");

    await click(edition, "Décaler l'échéance du projet au 10 mars 2027");
    await flushPromises();

    expect(apiSend.mock.calls.at(-1)![3]).toEqual({ title: TASK.title, due_on: "2027-03-10", move_deadline: true });
    expect(wrapper.text()).toContain("l'échéance de son projet décalée");
  });

  it("quotes the member's message and offers the template's button", async () => {
    const member = { kind: "member" as const, url: "/admin/infractions/user/5" };
    serve([
      { ...REQUEST, body: "Ajoutez Mausritter ?", button: { label: "Créer le système", url: "/admin/systems/new?tache=7" } },
      { ...TASK, id: 8, source: "report", links: [member], button: { label: "Sanctionner", url: member.url } },
      { ...TASK, id: 9, source: "report", button: { label: "Charte", url: "https://exemple.org/" } },
    ]);
    const wrapper = await mountPage();
    const asked = wrapper.get('[data-todo="7"]');
    expect(asked.get("blockquote").text()).toBe("Ajoutez Mausritter ?");
    expect(asked.get('a[href="/admin/systems/new?tache=7"]').text()).toBe("Créer le système");
    const report = wrapper.get('[data-todo="8"]');
    expect(report.findAll(`a[href="${member.url}"]`).map((link) => link.text())).toEqual(["Sanctionner"]);
    expect(wrapper.get('[data-todo="9"] a[href="https://exemple.org/"]').text()).toBe("Charte");
  });

  it("gives the GM role a member asks for", async () => {
    const asking: Todo = { ...TASK, source: "gm_role", steps: [], asks_gm_role: true };
    serve([asking, { ...TASK, id: 8 }]);
    const wrapper = await mountPage();
    expect(wrapper.findAll("button").filter((each) => each.text() === "Donner le rôle")).toHaveLength(1);

    await click(wrapper, "Donner le rôle");

    expect(apiSend).toHaveBeenCalledWith("post", "/todos/{todoId}/gm-role/", { todoId: 7 });
    expect(wrapper.text()).toContain("Bob reçoit le rôle MJ");
    expect(logText(entry("gm_role_given"))).toBe("a donné le rôle MJ");
    expect(logText(entry("moderation_post"))).toBe("a ouvert un post de modération");
  });

  it("sanctions the member a task's moderation post is about, and shows what it led to", async () => {
    const url = "/admin/infractions/user/66?tache=7";
    serve([{ ...TASK, sanction_url: url, infractions: [{ id: 3, severity: 2 }] }]);
    const wrapper = await mountPage();
    const card = wrapper.get('[data-todo="7"]');
    const sanction = card.findAll("a").find((each) => each.text() === "Sanctionner");
    expect(sanction?.attributes("href")).toBe(url);
    expect(card.text()).toContain("Infraction enregistrée : Avertissement");
    expect(card.findAll("a").find((each) => each.text() === "Avertissement")?.attributes("href")).toBe(
      "/admin/infractions/3/edit",
    );
  });

  it("unfolds the task a Discord message links to, shown apart when not listed", async () => {
    serve([TASK], { ...TASK, id: 9, title: "Vieille tâche", status: "done", done_by: BOB, done_at: TASK.created_at });
    const wrapper = await mountPage("?tache=9");

    const card = wrapper.get('[data-todo="9"]');
    expect(wrapper.findAll("h2")[0]!.text()).toBe("Tâche demandée");
    expect(card.get("ol").text()).toContain("a créé la tâche");
    await click(card, "Rouvrir");
    expect(apiSend).toHaveBeenCalledWith("post", "/todos/{todoId}/reopen/", { todoId: 9 });
  });

  it("says when the linked task no longer exists", async () => {
    expect((await mountPage("?tache=99")).text()).toContain("Tâche introuvable.");
  });
});
