/**
 * The admins' todo: what its page and cards share (words of a deadline, of a
 * log line, of a refusal, and the search's fields). Deadlines are Paris days.
 */

import { ApiError, type Schemas } from "@shared/api/client";
import { formatDate, toParisInput } from "@shared/format";
import type { SearchField, SearchSchema } from "@shared/search/query";

import { actionError } from "../gameDetails";

export type Todo = Schemas["Todo"];
export type TodoCounts = Schemas["TodoCounts"];
export type TodoLogEntry = Schemas["TodoLogEntry"];
export type TodoTemplate = Schemas["TodoTemplate"];
export type TodoReplySetting = Schemas["TodoReplySetting"];

/** The service's limits (`TODO_*` in config/constants.py). */
export const TITLE_MAX = 120;
export const COMMENT_MAX = 500;
export const STEP_MAX = 100;
export const STEPS_MAX = 20;
export const REPLY_MAX = 500;
export const GIF_URL_MAX = 500;

const DAY_MS = 86_400_000;
/** From how many days before its deadline a task stands out (when it is recalled). */
const SOON_DAYS = 2;
/** After how many days without a change an undated task stands out (when it is recalled). */
const IDLE_DAYS = 7;

export const SOURCES: Record<Todo["source"], { label: string; icon: string }> = {
  manual: { label: "Créée à la main", icon: "ph-pencil-simple" },
  message: { label: "Message Discord", icon: "ph-chat-text" },
  report: { label: "Signalement", icon: "ph-warning-octagon" },
  system: { label: "Alerte QuestMaster", icon: "ph-robot" },
  departure: { label: "Départ du serveur", icon: "ph-sign-out" },
  age: { label: "Rappel annuel", icon: "ph-cake" },
  age_request: { label: "Âge à valider", icon: "ph-shield-check" },
  gm_role: { label: "Demande du rôle MJ", icon: "ph-crown" },
  news: { label: "Actualités du mois", icon: "ph-newspaper" },
};

/** The words of a task's links (the same as on Discord). */
export const LINKS: Record<Todo["links"][number]["kind"], string> = {
  game: "Voir l'annonce",
  channel: "Ouvrir le salon",
  member: "Modérer la personne",
  member_games: "Voir ses parties",
  member_page: "Ouvrir sa fiche",
  thanks: "Voir les remerciements",
  message: "Voir le message",
  discord_tasks: "Ouvrir les tâches Discord",
  system: "Compléter le système",
  moderation: "Voir le post de modération",
  project: "Voir le projet",
};

/** Where the requests a template recognises come from. */
export const ORIGINS: Record<TodoTemplate["origins"][number], string> = {
  message: "Message d'un membre",
  report_person: "Signalement d'une personne",
  report_thanks: "Signalement d'un remerciement ou d'une lettre",
  report_other: "Autre signalement",
};

/** Whether an address is a picture's, which Discord shows in the reply (`_PICTURES` in todo_message.py). */
export function isPicture(url: string): boolean {
  return /\.(gif|webp|png|jpe?g)$/i.test(url.split(/[?#]/)[0]!);
}

/** An instant's day in Paris, `YYYY-MM-DD`. */
const parisDay = (iso: string) => toParisInput(iso).slice(0, 10);
const daysBetween = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / DAY_MS);

/** What a card says of a task's timing, and how much it stands out. */
export interface Timing {
  text: string;
  tone: "late" | "soon" | "";
}

/**
 * A task's deadline in words.
 *
 * @param due - The deadline, `YYYY-MM-DD`.
 * @param now - The current instant (ISO 8601).
 * @returns « en retard de 2 j », « pour demain », « pour le 24 déc. 2027 »…
 */
export function dueTiming(due: string, now = new Date().toISOString()): Timing {
  const days = daysBetween(parisDay(now), due);
  if (days < 0) return { text: `en retard de ${-days} j`, tone: "late" };
  const tone = days <= SOON_DAYS ? "soon" : "";
  if (days === 0) return { text: "pour aujourd'hui", tone };
  if (days === 1) return { text: "pour demain", tone };
  return { text: `pour le ${formatDate(due, "short")}`, tone };
}

/**
 * A done task's badge: an open one has none, its person (or « Personne ») says
 * whether it is taken.
 */
export const TODO_DONE = { label: "Terminée", badge: "badge-success" } as const;

/**
 * Since when an undated open task has not changed, once it is long.
 *
 * @param todo - The task.
 * @param now - The current instant (ISO 8601).
 * @returns « sans changement depuis 8 j », or null.
 */
export function idleText(todo: Todo, now = new Date().toISOString()): string | null {
  // Out of #admin-todo, a task is not recalled for being idle.
  // Nor while it waits on another task.
  if (todo.status === "done" || todo.due_on || !todo.in_channel || todo.blocked) return null;
  const days = daysBetween(parisDay(todo.changed_at), parisDay(now));
  return days >= IDLE_DAYS ? `sans changement depuis ${days} j` : null;
}

export const commentsOf = (todo: Todo) => todo.log.filter((entry) => entry.action === "commented");

const REMINDERS: Record<string, string> = {
  soon: "la date limite approche",
  late: "la date limite est dépassée",
  idle: "aucun changement depuis 7 jours",
};

/** A log line after its author's name (a comment is shown apart). */
export function logText({ action, detail }: TodoLogEntry): string {
  const left = Number(detail);
  switch (action) {
    case "created":
      return "a créé la tâche";
    case "reported":
      return "a fait un signalement, la tâche est créée";
    case "alerted":
      return `signale ${left} tâche${left > 1 ? "s" : ""} Discord en échec`;
    case "departed":
      return "signale que cette personne a quitté le serveur";
    case "returned":
      return "signale que cette personne est revenue sur le serveur";
    case "replied":
      return "a répondu au membre";
    case "reply_failed":
      return "n'a pas pu répondre au membre : son message a été supprimé, ou le salon est inaccessible";
    case "edited":
      return "a modifié le titre";
    case "system_created":
      return `a créé le système « ${detail} »`;
    case "gm_role_given":
      return "a donné le rôle MJ";
    case "moderation_post":
      return "a ouvert un post de modération";
    case "taken":
      return "a pris la tâche";
    case "released":
      return "a rendu la tâche";
    case "finished":
      return detail
        ? `a terminé la tâche (${left} sous-tâche${left > 1 ? "s" : ""} non cochée${left > 1 ? "s" : ""})`
        : "a terminé la tâche";
    case "reopened":
      return "a rouvert la tâche";
    case "step_added":
      return `a ajouté la sous-tâche « ${detail} »`;
    case "step_removed":
      return `a retiré la sous-tâche « ${detail} »`;
    case "step_checked":
      return `a coché « ${detail} »`;
    case "step_unchecked":
      return `a décoché « ${detail} »`;
    case "posted":
      return "l'a postée dans #admin-todo";
    case "unposted":
      return "l'a retirée de #admin-todo";
    case "after_set":
      return detail ? `l'a placée après ${titlesText(detail.split("\n"))}` : "l'a libérée : elle n'attend plus aucune tâche";
    case "unblocked":
      return `l'a débloquée en terminant « ${detail} »`;
    case "due_set":
      return `a fixé la date limite au ${formatDate(detail ?? "", "long")}`;
    case "due_removed":
      return "a retiré la date limite";
    case "reminded":
      return `a envoyé un rappel : ${REMINDERS[detail ?? ""] ?? "tâche en attente"}`;
    default:
      return `a écrit : « ${detail} »`;
  }
}

/** Titles in words: « Devis » et « Salle ». */
export function titlesText(titles: string[]): string {
  const each = titles.map((title) => `« ${title} »`);
  return each.length > 1 ? `${each.slice(0, -1).join(", ")} et ${each.at(-1)}` : (each[0] ?? "");
}

const BY_QUESTMASTER = ["reminded", "alerted", "departed", "returned", "reply_failed"];

/** Who a log line is about: QuestMaster acts by itself too, an account may be deleted. */
export function logAuthor(entry: TodoLogEntry): string {
  return entry.user?.name ?? (BY_QUESTMASTER.includes(entry.action) ? "QuestMaster" : "Ancien membre");
}

/**
 * A refused order between a project's tasks, in French: the task at odds comes
 * with the refusal.
 *
 * @param error - The refusal.
 * @returns Its words, or "" for another refusal.
 */
export function orderError(error: unknown): string {
  if (!(error instanceof ApiError)) return "";
  const title = typeof error.details.title === "string" ? error.details.title : "";
  const day = typeof error.details.due_on === "string" ? formatDate(error.details.due_on, "long") : "";
  switch (error.code) {
    case "TASK_BEFORE_BLOCKER":
      return `Elle attend « ${title} », prévue le ${day} : choisissez une date le même jour ou après.`;
    case "TASK_AFTER_DEPENDENT":
      return `« ${title} » l'attend et est prévue le ${day} : choisissez une date le même jour ou avant.`;
    case "TODO_DEPENDENCY_CYCLE":
      return `« ${title} » attend déjà cette tâche : elle ne peut pas l'attendre à son tour.`;
    case "TODO_BLOCKED":
      return "Cette tâche attend encore d'autres tâches : rechargez la page pour les voir.";
    default:
      return "";
  }
}

/** A refused write, in French. */
export function todoError(error: unknown): string {
  const order = orderError(error);
  if (order) return order;
  return actionError(error, "Impossible d'enregistrer ce changement. Réessayez.", {
    TODO_DONE: "Cette tâche vient d'être terminée par quelqu'un d'autre.",
    TODO_NOT_DONE: "Cette tâche est déjà rouverte.",
    TODO_ALREADY_TAKEN: "Quelqu'un d'autre vient de prendre cette tâche.",
    TODO_NOT_YOURS: "Cette tâche a été reprise par quelqu'un d'autre.",
    TODO_STEPS_LEFT: "Une sous-tâche vient d'être ajoutée ou décochée : vérifiez la liste.",
    TODO_TOO_MANY_STEPS: `Une tâche a ${STEPS_MAX} sous-tâches au maximum.`,
    TODO_NO_GM_ROLE: "Cette personne n'a plus de compte : le rôle n'a pas été donné.",
    TODO_NO_SYSTEM: "Le système de cette demande a déjà été renseigné.",
    TASK_AFTER_DEADLINE: "Cette date est après l'échéance de son projet : choisissez une date avant, ou décalez l'échéance.",
    TODO_BLOCKER_INVALID: "Une tâche n'attend que d'autres tâches de son projet.",
    VALIDATION_ERROR: `Vérifiez la saisie : un titre de ${TITLE_MAX} caractères au maximum, des sous-tâches de ${STEP_MAX}.`,
    ADMIN_REQUIRED: "Seul·es les admins peuvent agir sur ces tâches.",
    VIEWING_AS: "Quittez l'incarnation pour agir sur la todo.",
    NOT_FOUND: "Cette tâche, une tâche qu'elle attend ou cette sous-tâche n'existe plus.",
  });
}

/** A refused « Ma réponse », in French. */
export function replyRefusal(error: unknown): string {
  return actionError(error, "Impossible d'enregistrer votre réponse. Réessayez.", {
    VALIDATION_ERROR: `Vérifiez la saisie : une adresse qui commence par https://, un message de ${REPLY_MAX} caractères au maximum.`,
    ADMIN_REQUIRED: "Seul·es les admins ont une réponse à régler.",
    VIEWING_AS: "Quittez l'incarnation pour régler votre réponse.",
  });
}

/** Which tasks the search asks for (`état:`), as the API's `view`. */
export const STATE_FIELD: SearchField = {
  key: "état",
  aliases: ["etat", "statut"],
  description: "À prendre, à moi ou faites (sans filtre : tout ce qui reste à traiter)",
  kind: "enum",
  multiple: false,
  negatable: false,
  values: [
    { value: "unassigned", label: "à-prendre", aliases: ["libre"] },
    { value: "mine", label: "à-moi", aliases: ["mes-taches", "moi"] },
    { value: "done", label: "faites", aliases: ["journal", "terminées", "finies"] },
  ],
};

/**
 * The search's fields.
 *
 * @param counts - The counts, once loaded: who finished tasks (`par:`).
 * @returns The schema.
 */
export function todoSearchSchema(counts: TodoCounts | null): SearchSchema {
  return {
    text: "le titre, le message cité, les commentaires et les personnes",
    fields: [
      STATE_FIELD,
      {
        key: "origine",
        aliases: ["source"],
        description: "D'où vient la tâche",
        kind: "enum",
        multiple: false,
        negatable: false,
        values: [
          { value: "manual", label: "main" },
          { value: "message", label: "message" },
          { value: "report", label: "signalement" },
          { value: "system", label: "alerte" },
          { value: "departure", label: "départ" },
          { value: "age", label: "âge" },
          { value: "age_request", label: "âge-à-valider" },
          { value: "gm_role", label: "rôle-mj" },
          { value: "news", label: "actualités" },
        ],
      },
      {
        key: "par",
        aliases: ["fait-par"],
        description: "Qui a terminé la tâche",
        kind: "enum",
        multiple: false,
        negatable: false,
        values: (counts?.finishers ?? []).map(({ user, count }) => ({
          value: user.id,
          label: user.name,
          hint: String(count),
        })),
      },
    ],
  };
}
