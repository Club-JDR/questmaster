/**
 * The admins' projects: what their page and dialogs share (the words of a
 * status, of a log line, of a refusal). Each project lives in a post of the
 * projects' forum; the bot keeps its tags (type and status) in step.
 */

import type { Schemas } from "@shared/api/client";
import { formatDate } from "@shared/format";
import type { SearchSchema } from "@shared/search/query";

import { actionError } from "../gameDetails";

export type Project = Schemas["Project"];
export type ProjectKind = Schemas["ProjectKind"];
export type ProjectCounts = Schemas["ProjectCounts"];
export type ProjectLogEntry = Schemas["ProjectLogEntry"];
export type ProjectMilestone = Schemas["ProjectMilestone"];
export type ProjectValidation = Schemas["ProjectValidation"];
export type ProjectTask = Schemas["ProjectTask"];
export type ProjectStats = Schemas["ProjectStats"];
export type ProjectFigures = Schemas["ProjectFigures"];
export type ProjectAnswerChoice = ProjectValidation["answers"][number]["choice"];
export type ProjectStatus = Project["status"];

/** The service's limits (`PROJECT_*` in config/constants.py). */
export const TITLE_MAX = 100;
export const OPENING_MAX = 1800;
export const NOTE_MAX = 500;
export const KIND_MAX = 20;
export const IDLE_DAYS_DEFAULT = 21;
export const IDLE_DAYS_MAX = 365;
export const MILESTONE_TITLE_MAX = 100;
export const MILESTONES_MAX = 30;
export const RECAP_MAX = 1500;
export const COMMENT_MAX = 500;
export const CONCLUSION_MAX = 500;

/** The answers to a validation, in the buttons' order on Discord. */
export const ANSWERS: Record<ProjectAnswerChoice, string> = {
  agree: "D'accord",
  disagree: "Pas d'accord",
  no_opinion: "Sans avis",
};

/** The badge of an answer. */
export const ANSWER_BADGES: Record<ProjectAnswerChoice, string> = {
  agree: "badge-success",
  disagree: "badge-error",
  no_opinion: "badge-ghost",
};

/** The words of a status, the same as the post's tag. */
export const STATUSES: Record<ProjectStatus, string> = {
  idea: "Idée",
  active: "En cours",
  paused: "En pause",
  done: "Terminé",
  dropped: "Abandonné",
};

/** The statuses an open project can be set to here (ending goes through its own buttons). */
export const OPEN_STATUSES: NonNullable<Schemas["ProjectUpdate"]["status"]>[] = ["idea", "active", "paused"];

export const isClosed = (project: Project) => project.status === "done" || project.status === "dropped";

/** The badge of a status. */
export const STATUS_BADGES: Record<ProjectStatus, string> = {
  idea: "badge-ghost",
  active: "badge-info",
  paused: "badge-warning",
  done: "badge-success",
  dropped: "badge-neutral",
};

/**
 * A log line after its author's name.
 *
 * @param entry - The line.
 * @param people - Names by Discord id, to name a new person in charge.
 * @returns « a fixé l'échéance au 12 avril 2027 »…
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
    case "due_set":
      return `a fixé l'échéance au ${formatDate(detail ?? "", "long")}`;
    case "due_removed":
      return "a retiré l'échéance";
    case "idle_set":
      return `a réglé la mise en sommeil à ${detail} jours sans message`;
    case "lead_set":
      return `a confié le projet à ${people.get(detail ?? "") ?? "un·e admin"}`;
    case "lead_removed":
      return "a retiré la personne qui porte le projet";
    case "status_set":
      return `a passé le projet en « ${STATUSES[detail as ProjectStatus] ?? detail} »`;
    case "finished":
      return detail ? `a terminé le projet : « ${detail} »` : "a terminé le projet";
    case "dropped":
      return `a abandonné le projet : « ${detail} »`;
    case "reopened":
      return "a rouvert le projet";
    case "interested":
      return "s'y intéresse";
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
      return `a rappelé le jalon « ${detail} » dans le post`;
    case "reminded_late":
      return `a signalé dans le post que le jalon « ${detail} » est dépassé`;
    case "reminded_idle":
      return "a demandé dans le post si le projet continue";
    case "reminded_validation":
      return "a rappelé la validation à celles et ceux qui n'ont pas répondu";
    case "validation_asked":
      return `a demandé une validation pour le ${formatDate(detail ?? "", "long")}`;
    case "validation_answered":
      return `a répondu « ${ANSWERS[detail as ProjectAnswerChoice] ?? detail} » à la validation`;
    case "validation_closed":
      return `a clos la validation : « ${detail} »`;
    case "task_added":
      return `a créé la tâche liée « ${detail} »`;
    default:
      return "ne s'y intéresse plus";
  }
}

/** A refused write, in French. */
export function projectError(error: unknown): string {
  return actionError(error, "Impossible d'enregistrer ce changement. Réessayez.", {
    PROJECT_CLOSED: "Ce projet vient d'être terminé ou abandonné.",
    PROJECT_NOT_CLOSED: "Ce projet est déjà rouvert.",
    PROJECT_NO_FORUM: "Le forum des projets n'est pas réglé : renseignez-le dans les paramètres.",
    PROJECT_BAD_POST: "Ce n'est pas un post Discord : collez son lien ou son identifiant.",
    PROJECT_POST_KNOWN: "Ce post est déjà suivi par un projet.",
    PROJECT_LEAD_NOT_ADMIN: "Seul·e un·e admin peut porter un projet.",
    PROJECT_KIND_TAKEN: "Un autre type porte déjà ce nom.",
    PROJECT_KIND_USED: "Des projets ont ce type : changez-les de type d'abord.",
    PROJECT_TOO_MANY_KINDS: "Le forum n'a plus de place pour une étiquette de type.",
    PROJECT_TOO_MANY_MILESTONES: `Un projet a ${MILESTONES_MAX} jalons au maximum.`,
    PROJECT_VALIDATION_OPEN: "Une validation est déjà ouverte sur ce projet : closez-la d'abord.",
    PROJECT_VALIDATION_CLOSED: "Cette validation vient d'être close.",
    PROJECT_NOT_LEAD: "Seule la personne qui porte le projet peut clore sa validation.",
    VALIDATION_ERROR: `Vérifiez la saisie : un titre de ${TITLE_MAX} caractères au maximum, une raison pour un abandon, une mise en sommeil entre 1 et ${IDLE_DAYS_MAX} jours.`,
    ADMIN_REQUIRED: "Seul·es les admins suivent les projets.",
    VIEWING_AS: "Quittez l'incarnation pour agir sur les projets.",
    NOT_FOUND: "Ce projet, ce jalon, cette validation ou ce type n'existe plus.",
  });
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
        description: "Les miens, ceux à valider, ou terminés et abandonnés (sans filtre : les projets ouverts)",
        kind: "enum",
        multiple: false,
        negatable: false,
        values: [
          { value: "mine", label: "miens", aliases: ["moi", "à-moi"] },
          { value: "to_answer", label: "à-valider", aliases: ["validation", "à-répondre"] },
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

/** Who wrote a log line: QuestMaster writes the reminders. */
export function logAuthor(entry: ProjectLogEntry): string {
  if (entry.user) return entry.user.name;
  return entry.action.startsWith("reminded_") ? "QuestMaster" : "Ancien membre";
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

/** A milestone still to do whose day passed (Paris days, as `YYYY-MM-DD`). */
export const isLate = (milestone: ProjectMilestone, today: string) => !milestone.done_at && milestone.due_on < today;

/** The validation still open on a project, if any. */
export const openValidation = (project: Project) => project.validations.find((v) => !v.closed_at) ?? null;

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

/** The badge of a linked task's status. */
export const TASK_BADGES: Record<ProjectTask["status"], string> = {
  unassigned: "badge-ghost",
  taken: "badge-info",
  done: "badge-success",
};

/**
 * A share of milestones met, in words.
 *
 * @param figures - The year's figures.
 * @returns « 9 sur 12 », or « — » with none due.
 */
export const milestonesMet = (figures: ProjectFigures) =>
  figures.milestones_due ? `${figures.milestones_met} sur ${figures.milestones_due}` : "—";

/** A median duration, in days. */
export const medianText = (figures: ProjectFigures) => (figures.median_days === null ? "—" : `${figures.median_days} j`);
