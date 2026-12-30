/**
 * The admins' projects: what their page and dialogs share (the words of a
 * status, of a log line, of a refusal). Each project lives in a post of the
 * projects' forum; the bot keeps its tags (type and status) in step.
 */

import { ApiError, type Schemas } from "@shared/api/client";
import { formatDate, toParisInput } from "@shared/format";
import type { SearchSchema } from "@shared/search/query";

import { actionError } from "../gameDetails";
import { orderError, titlesText } from "./todos";

export type Project = Schemas["Project"];
export type ProjectKind = Schemas["ProjectKind"];
export type ProjectCounts = Schemas["ProjectCounts"];
export type ProjectLogEntry = Schemas["ProjectLogEntry"];
export type ProjectValidation = Schemas["ProjectValidation"];
export type ProjectTask = Schemas["ProjectTask"];
export type ProjectStats = Schemas["ProjectStats"];
export type ProjectFigures = Schemas["ProjectFigures"];
export type ProjectAnswerChoice = ProjectValidation["answers"][number]["choice"];
export type ProjectRequestKind = ProjectValidation["kind"];
/**
 * A task written on a project's card: posted in #admin-todo only when
 * `inChannel`, once the tasks it waits on (`after`) are done.
 */
export interface NewProjectTask {
  title: string;
  dueOn: string | null;
  moveDeadline: boolean;
  inChannel: boolean;
  after: number[];
}
export type ProjectOutcome = NonNullable<ProjectValidation["outcome"]>;
export type ProjectStatus = Project["status"];

/** The service's limits (`PROJECT_*` in config/constants.py). */
export const TITLE_MAX = 100;
export const OPENING_MAX = 1800;
export const NOTE_MAX = 500;
export const KIND_MAX = 20;
export const IDLE_DAYS_DEFAULT = 21;
export const IDLE_DAYS_MAX = 365;
export const RECAP_MAX = 1500;
export const COMMENT_MAX = 500;
export const CONCLUSION_MAX = 500;
export const INFO_MAX = 1500;

/** The kinds of request for the admins' opinion, and what each one does. */
export const REQUEST_KINDS: Record<ProjectRequestKind, { label: string; hint: string }> = {
  consultation: {
    label: "Consultation",
    hint: "Les admins donnent leur avis ; rien ne bloque. Vous concluez en la clôturant.",
  },
  validation: {
    label: "Validation",
    hint: "Les admins valident l'orientation avant que le projet avance. Comptée comme un vote des admins, elle se clôt d'elle-même après sa date.",
  },
};

/** A counted validation's outcome, and its badge. */
export const OUTCOMES: Record<ProjectOutcome, { label: string; badge: string }> = {
  adopted: { label: "Validée", badge: "badge-success" },
  rejected: { label: "Rejetée", badge: "badge-error" },
  no_quorum: { label: "Sans suite", badge: "badge-warning" },
};

/** What adopts a validation (Paramètres › Votes des admins, frozen when it is asked). */
export const MAJORITIES: Record<NonNullable<ProjectValidation["majority"]>, string> = {
  simple: "plus de la moitié",
  two_thirds: "au moins deux tiers",
  three_quarters: "au moins trois quarts",
  unanimity: "l'unanimité",
};

/** The answers to a request, in the buttons' order on Discord. */
export const ANSWERS: Record<ProjectAnswerChoice, string> = {
  agree: "D'accord",
  suggestion: "Suggestion",
  objection: "Objection",
  no_opinion: "Sans avis",
};

/** The badge of an answer. */
export const ANSWER_BADGES: Record<ProjectAnswerChoice, string> = {
  agree: "badge-success",
  suggestion: "badge-info",
  objection: "badge-error",
  no_opinion: "badge-ghost",
};

/** The words of a status, the same as the post's tag. */
export const STATUSES: Record<ProjectStatus, string> = {
  active: "En cours",
  paused: "En attente",
  done: "Terminé",
  dropped: "Abandonné",
};


export const isClosed = (project: Project) => project.status === "done" || project.status === "dropped";

/** The badge of a status. */
export const STATUS_BADGES: Record<ProjectStatus, string> = {
  active: "badge-info",
  paused: "badge-warning",
  done: "badge-success",
  dropped: "badge-neutral",
};

/** Whether a log line's detail is a day (`YYYY-MM-DD`): a deadline recalled, not a milestone's title. */
const isDay = (detail: string | null): detail is string => /^\d{4}-\d{2}-\d{2}$/.test(detail ?? "");

/**
 * The log line of a request: its kind and its day.
 *
 * @param detail - `<kind> <YYYY-MM-DD>`.
 * @returns « a demandé une consultation pour le 15 janvier 2027 ».
 */
function askedText(detail: string | null): string {
  const [kind, day] = (detail ?? "").split(" ");
  const what = kind === "consultation" ? "une consultation" : "une validation";
  return `a demandé ${what} pour le ${formatDate(day ?? "", "long")}`;
}

/**
 * A log line after its author's name.
 *
 * @param entry - The line.
 * @param people - Names by Discord id, to name a new person in charge.
 * @returns « a confié le projet à Ada »…
 */
export function logText({ action, detail }: ProjectLogEntry, people: Map<string, string>): string {
  switch (action) {
    case "created":
      return "a créé le projet";
    case "imported":
      return "a fait suivre un post du forum";
    case "edited":
      return `a renommé le projet « ${detail} »`;
    case "kind_set":
      return `a changé le type : ${detail}`;
    case "idle_set":
      return `a réglé la mise en sommeil à ${detail} jours sans message`;
    case "lead_set":
      return `a confié le projet à ${people.get(detail ?? "") ?? "un·e admin"}`;
    case "lead_removed":
      return "a retiré la personne qui porte le projet";
    // From before a project started under way (« Idée » then « En cours »).
    case "status_set":
      return `a passé le projet en « ${detail === "idea" ? "Idée" : (STATUSES[detail as ProjectStatus] ?? detail)} »`;
    case "finished":
      return detail ? `a terminé le projet : « ${detail} »` : "a terminé le projet";
    case "dropped":
      return `a abandonné le projet : « ${detail} »`;
    case "reopened":
      return "a rouvert le projet";
    case "on_hold":
      return `a mis le projet en attente : « ${detail} »`;
    case "resumed":
      return detail ? `a repris le projet : « ${detail} »` : "a repris le projet";
    case "informed":
      return `a informé : « ${detail} »`;
    case "interested":
      return "s'y intéresse";
    // The milestones' lines, from before a project's steps became tasks of the todo.
    case "milestone_added":
      return `a ajouté le jalon « ${detail} »`;
    case "milestone_changed":
      return `a modifié le jalon « ${detail} »`;
    case "milestone_removed":
      return `a retiré le jalon « ${detail} »`;
    case "milestone_done":
      return `a coché le jalon « ${detail} »`;
    case "milestone_undone":
      return `a décoché le jalon « ${detail} »`;
    case "reminded_soon":
      return isDay(detail)
        ? `a rappelé dans le post l'échéance du ${formatDate(detail, "long")}`
        : `a rappelé le jalon « ${detail} » dans le post`;
    case "reminded_late":
      return isDay(detail)
        ? `a signalé dans le post que l'échéance du ${formatDate(detail, "long")} est dépassée`
        : `a signalé dans le post que le jalon « ${detail} » est dépassé`;
    case "reminded_idle":
      return "a demandé dans le post si le projet continue";
    case "reminded_validation":
      return "a rappelé la demande d'avis à celles et ceux qui n'ont pas répondu";
    case "validation_asked":
      return askedText(detail);
    case "validation_answered":
      return `a répondu « ${ANSWERS[detail as ProjectAnswerChoice] ?? detail} » à la demande d'avis`;
    case "validation_closed":
      return `a clos la demande d'avis : « ${detail} »`;
    case "validation_counted":
      return `a clos la validation : ${OUTCOMES[detail as ProjectOutcome]?.label.toLowerCase() ?? detail}`;
    case "validation_concluded":
      return `a conclu la validation : « ${detail} »`;
    case "task_added":
      return `a créé la tâche liée « ${detail} »`;
    case "task_done":
      return `a terminé la tâche liée « ${detail} »`;
    case "task_late":
      return `a signalé que la tâche liée « ${detail} » a dépassé sa date limite`;
    case "due_set":
      return `a fixé l'échéance au ${formatDate(detail ?? "", "long")}`;
    case "due_removed":
      return "a retiré l'échéance";
    default:
      return "ne s'y intéresse plus";
  }
}

/** A refused write, in French. */
export function projectError(error: unknown): string {
  const words = deadlineError(error) || orderError(error);
  if (words) return words;
  return actionError(error, "Impossible d'enregistrer ce changement. Réessayez.", {
    PROJECT_CLOSED: "Ce projet vient d'être terminé ou abandonné.",
    PROJECT_NOT_CLOSED: "Ce projet est déjà rouvert.",
    PROJECT_ON_HOLD: "Ce projet est déjà en attente : reprenez-le d'abord.",
    PROJECT_NOT_ON_HOLD: "Ce projet n'est plus en attente.",
    PROJECT_NO_FORUM: "Le forum des projets n'est pas réglé : renseignez-le dans les paramètres.",
    PROJECT_BAD_POST: "Ce n'est pas un post Discord : collez son lien ou son identifiant.",
    PROJECT_POST_KNOWN: "Ce post est déjà suivi par un projet.",
    PROJECT_LEAD_NOT_ADMIN: "Seul·e un·e admin peut en être chargé·e : choisissez un·e admin.",
    PROJECT_KIND_TAKEN: "Un autre type porte déjà ce nom.",
    PROJECT_KIND_USED: "Des projets ont ce type : changez-les de type d'abord.",
    PROJECT_TOO_MANY_KINDS: "Le forum n'a plus de place pour une étiquette de type.",
    PROJECT_VALIDATION_OPEN: "Une demande d'avis est déjà ouverte sur ce projet : closez-la d'abord.",
    PROJECT_VALIDATION_CLOSED: "Cette demande d'avis vient d'être close.",
    PROJECT_NOT_LEAD: "Seule la personne qui porte le projet peut clore sa demande d'avis.",
    PROJECT_OBJECTION_REASON: "Une objection dit sa raison : écrivez-la dans le commentaire.",
    PROJECT_NOT_CONCLUDABLE: "Cette validation a déjà sa conclusion.",
    VALIDATION_ERROR: `Vérifiez la saisie : un titre de ${TITLE_MAX} caractères au maximum, une raison pour un abandon ou une mise en attente, une info écrite, une mise en sommeil entre 1 et ${IDLE_DAYS_MAX} jours.`,
    ADMIN_REQUIRED: "Seul·es les admins suivent les projets.",
    VIEWING_AS: "Quittez l'incarnation pour agir sur les projets.",
    NOT_FOUND: "Ce projet, cette demande d'avis ou ce type n'existe plus.",
  });
}

/**
 * A task's day and its project's deadline at odds, in French: the days come with the refusal.
 *
 * @param error - The refusal.
 * @returns Its words, or "" for another refusal.
 */
export function deadlineError(error: unknown): string {
  if (!(error instanceof ApiError)) return "";
  const day = typeof error.details.due_on === "string" ? formatDate(error.details.due_on, "long") : "";
  if (error.code === "TASK_AFTER_DEADLINE")
    return `Cette date est après l'échéance du projet, le ${day} : choisissez une date avant, ou décalez l'échéance.`;
  if (error.code === "PROJECT_DEADLINE_BEFORE_TASK")
    return `La tâche « ${String(error.details.title)} » est prévue le ${day} : choisissez une échéance après, ou avancez d'abord la tâche dans la todo.`;
  return "";
}

/**
 * The search's fields: the list (`état:`) and the type (`type:`).
 *
 * @param kinds - The types, once loaded.
 * @returns The schema.
 */
export function projectSearchSchema(kinds: ProjectKind[]): SearchSchema {
  return {
    text: "le titre et les personnes",
    fields: [
      {
        key: "état",
        aliases: ["etat", "statut"],
        description:
          "Les miens, ceux à valider, ceux en attente, ou terminés et abandonnés (sans filtre : les projets ouverts)",
        kind: "enum",
        multiple: false,
        negatable: false,
        values: [
          { value: "mine", label: "miens", aliases: ["moi", "à-moi"] },
          { value: "to_answer", label: "à-valider", aliases: ["validation", "à-répondre"] },
          { value: "waiting", label: "en-attente", aliases: ["attente", "bloqués"] },
          { value: "closed", label: "terminés", aliases: ["abandonnés", "clos", "fermés"] },
        ],
      },
      {
        key: "type",
        aliases: ["genre"],
        description: "Le type du projet",
        kind: "enum",
        multiple: false,
        negatable: false,
        values: kinds.map((kind) => ({ value: String(kind.id), label: kind.name })),
      },
    ],
  };
}

const DAY_MS = 86_400_000;

/** Who wrote a log line: QuestMaster writes the reminders and closes the validations due. */
export function logAuthor(entry: ProjectLogEntry): string {
  if (entry.user) return entry.user.name;
  const ours = entry.action.startsWith("reminded_") || ["validation_counted", "task_late"].includes(entry.action);
  return ours ? "QuestMaster" : "Ancien membre";
}

/**
 * How long nobody wrote in a project's post, once it is idle.
 *
 * @param project - The project.
 * @param now - The current instant (ISO 8601).
 * @returns « En sommeil : aucun message dans le post depuis 23 jours », or null.
 */
export function idleText(project: Project, now = new Date().toISOString()): string | null {
  if (isClosed(project) || !project.last_message_at) return null;
  const days = Math.floor((Date.parse(now) - Date.parse(project.last_message_at)) / DAY_MS);
  return days >= project.idle_days ? `En sommeil : aucun message dans le post depuis ${days} jours` : null;
}

/** The current day in Paris, as `YYYY-MM-DD`. */
export const parisToday = (now = new Date().toISOString()) => toParisInput(now).slice(0, 10);

/** A task still to do whose deadline passed (Paris days, as `YYYY-MM-DD`). */
export const isLate = (task: ProjectTask, today: string) => !task.done_at && task.due_on !== null && task.due_on < today;

/**
 * A project's tasks still to do, the late ones first, then by deadline (those
 * without one last), then the oldest.
 *
 * @param project - The project.
 * @param today - The current day in Paris.
 * @returns The tasks.
 */
export function openTasks(project: Project, today: string): ProjectTask[] {
  const rank = (task: ProjectTask) => [isLate(task, today) ? 0 : 1, task.due_on ?? "9999-12-31", task.id] as const;
  return project.tasks
    .filter((task) => !task.done_at)
    .sort((a, b) => {
      const [x, y] = [rank(a), rank(b)];
      return x[0] - y[0] || x[1].localeCompare(y[1]) || x[2] - y[2];
    });
}

/**
 * The tasks of its project a task still waits on.
 *
 * @param project - The project.
 * @param task - One of its tasks.
 * @returns Those of its blockers still open, the oldest first.
 */
export const waitingOn = (project: Project, task: ProjectTask): ProjectTask[] =>
  project.tasks.filter((other) => task.after.includes(other.id) && !other.done_at);

/** A point of a project's timeline: a task, today, or its deadline. */
export interface TimelinePoint {
  key: string;
  /** Its day, `YYYY-MM-DD`. */
  day: string;
  /** `after`: an undated task placed right after the last task it waits on. */
  kind: "done" | "late" | "todo" | "after" | "today" | "deadline";
  title: string;
  /** Who has the task (who did it, once done). */
  who: ProjectTask["assignee"];
  /** What an `after` point waits on: « après « Devis » ». */
  note?: string;
  /** How many tasks it comes after on its day (0 for the others). */
  depth?: number;
}

const POINT_ORDER: Record<TimelinePoint["kind"], number> = {
  done: 0,
  late: 0,
  today: 1,
  todo: 2,
  after: 2,
  deadline: 3,
};

/**
 * The undated open tasks still waiting, each placed on the day of the last of
 * its blockers on the timeline (a placed one may place others in turn).
 *
 * @param project - The project.
 * @param days - The days of the tasks already placed, by id.
 * @returns Their points.
 */
function waitingPoints(project: Project, days: Map<number, string>): TimelinePoint[] {
  const points: TimelinePoint[] = [];
  const depths = new Map<number, number>();
  let left = project.tasks.filter((task) => !task.done_at && !task.due_on && task.blocked);
  for (let placed = true; placed && left.length; ) {
    placed = false;
    for (const task of left) {
      const anchors = task.after.filter((id) => days.has(id));
      if (!anchors.length || task.after.some((id) => left.some((other) => other.id === id))) continue;
      const day = anchors.map((id) => days.get(id)!).reduce((latest, other) => (other > latest ? other : latest));
      const depth = Math.max(...anchors.map((id) => depths.get(id) ?? 0)) + 1;
      const note = `après ${titlesText(waitingOn(project, task).map((other) => other.title))}`;
      points.push({ key: `task-${task.id}`, day, kind: "after", title: task.title, who: task.assignee, note, depth });
      days.set(task.id, day);
      depths.set(task.id, depth);
      placed = true;
    }
    left = left.filter((task) => !days.has(task.id));
  }
  return points;
}

/**
 * A project's timeline: its dated tasks on their day, those without one on the
 * day they were finished (once they are), or right after the last task they
 * still wait on, today while it is open, and its deadline last on its day.
 *
 * @param project - The project.
 * @param today - The current day in Paris.
 * @returns The points, by day.
 */
export function timeline(project: Project, today: string): TimelinePoint[] {
  const points: TimelinePoint[] = [];
  const days = new Map<number, string>();
  for (const task of project.tasks) {
    const day = task.due_on ?? (task.done_at ? toParisInput(task.done_at).slice(0, 10) : null);
    if (!day) continue;
    const kind = task.done_at ? "done" : isLate(task, today) ? "late" : "todo";
    points.push({ key: `task-${task.id}`, day, kind, title: task.title, who: task.done_by ?? task.assignee });
    days.set(task.id, day);
  }
  points.push(...waitingPoints(project, days));
  if (project.due_on) {
    points.push({ key: "deadline", day: project.due_on, kind: "deadline", title: "Échéance du projet", who: null });
  }
  if (points.length && !isClosed(project)) {
    points.push({ key: "today", day: today, kind: "today", title: "Aujourd'hui", who: null });
  }
  return points.sort(
    (a, b) =>
      a.day.localeCompare(b.day) || POINT_ORDER[a.kind] - POINT_ORDER[b.kind] || (a.depth ?? 0) - (b.depth ?? 0),
  );
}

/** The validation still open on a project, if any. */
export const openValidation = (project: Project) => project.validations.find((v) => !v.closed_at) ?? null;

/** A project's « Cadre validé »: its latest validation counted as adopted, if any. */
export const frameOf = (project: Project) => project.validations.find((v) => v.id === project.frame_id) ?? null;

/**
 * A validation's « for » and « against » (D'accord and Suggestion, Objection).
 *
 * @param validation - The validation.
 * @returns « 3 pour, 1 contre ».
 */
export function voteCount(validation: ProjectValidation): string {
  const pour = validation.answers.filter((a) => a.choice === "agree" || a.choice === "suggestion").length;
  const against = validation.answers.filter((a) => a.choice === "objection").length;
  return `${pour} pour, ${against} contre`;
}

/** Whether someone may close a project's validation: its lead, or any admin when it has none. */
export const canClose = (project: Project, me: string) => !project.lead || project.lead.id === me;

/**
 * How many answered each way.
 *
 * @param validation - The validation.
 * @returns « 2 d'accord, 1 pas d'accord », or « Aucune réponse ».
 */
export function answerTally(validation: ProjectValidation): string {
  const parts = (Object.keys(ANSWERS) as ProjectAnswerChoice[])
    .map((choice) => [validation.answers.filter((a) => a.choice === choice).length, ANSWERS[choice]] as const)
    .filter(([count]) => count > 0)
    .map(([count, label]) => `${count} ${label.toLowerCase()}`);
  return parts.length ? parts.join(", ") : "Aucune réponse";
}

/**
 * Where a linked task stands, in a few words.
 *
 * @param task - The task.
 * @returns « À prendre », « Prise par Ada », « Faite par Ada ».
 */
export function taskStatus(task: ProjectTask): string {
  if (task.status === "done") return task.done_by ? `Faite par ${task.done_by.name}` : "Faite";
  if (task.status === "taken") return task.assignee ? `Prise par ${task.assignee.name}` : "Prise";
  return "À prendre";
}

/**
 * A share of dated tasks finished by their deadline, in words.
 *
 * @param figures - The year's figures.
 * @returns « 9 sur 12 », or « — » with none due.
 */
export const tasksMet = (figures: ProjectFigures) =>
  figures.tasks_due ? `${figures.tasks_met} sur ${figures.tasks_due}` : "—";

/**
 * A share of the projects' own deadlines met, in words.
 *
 * @param figures - The year's figures.
 * @returns « 3 sur 4 », or « — » with none due.
 */
export const deadlinesMet = (figures: ProjectFigures) =>
  figures.deadlines_due ? `${figures.deadlines_met} sur ${figures.deadlines_due}` : "—";

/**
 * Whether a task's day falls after its project's deadline.
 *
 * @param project - The project.
 * @param dueOn - The task's day (`YYYY-MM-DD`), if any.
 * @returns True when both are set and the day is later.
 */
export const afterDeadline = (project: Project, dueOn: string | null) =>
  Boolean(dueOn && project.due_on && dueOn > project.due_on);

/** A median duration, in days. */
export const medianText = (figures: ProjectFigures) => (figures.median_days === null ? "—" : `${figures.median_days} j`);
