/**
 * The game page's report ("Signaler"): the templates a reporter starts from, the
 * people and sessions it may be about, and the body sent to
 * `POST /games/{slug}/alert/`. What the admins read is previewed by `AlertDialog.vue`.
 */
import type { Schemas } from "@shared/api/client";
import { formatSessionDay, formatTime } from "@shared/format";

export type AlertReason = NonNullable<Schemas["GameAlert"]["reason"]>;
export type ReporterRole = "gm" | "player" | "admin";
type Person = Schemas["PublicUser"];
type Session = Schemas["GameSession"];

/** Who a template may be about: the GM, a player, anyone at the table, or no one. */
type TargetKind = "gm" | "player" | "any" | "none";

export interface AlertTemplate {
  reason: AlertReason;
  label: string;
  icon: string;
  /** Who can pick it. */
  roles: ReporterRole[];
  target: TargetKind;
  /** Whether choosing someone is required (else "personne en particulier" is offered). */
  targetRequired: boolean;
  /** Whether a session is asked for. */
  session: boolean;
  /** The message's starting text: the questions the admins will need answered. */
  text: string;
}

const EVERYONE: ReporterRole[] = ["gm", "player", "admin"];
const NOT_THE_GM: ReporterRole[] = ["player", "admin"];

export const ALERT_TEMPLATES: AlertTemplate[] = [
  {
    reason: "gm_issue",
    label: "Problème avec le MJ",
    icon: "ph-crown",
    roles: NOT_THE_GM,
    target: "gm",
    targetRequired: true,
    session: true,
    text: "Ce qui s'est passé :\n\nEn avez-vous parlé avec le·a MJ ? \n",
  },
  {
    reason: "absence",
    label: "Joueur·euse absent·e",
    icon: "ph-user-minus",
    roles: EVERYONE,
    target: "player",
    targetRequired: true,
    session: true,
    text: "Absent·e sans prévenir à cette session.\nDéjà arrivé auparavant : \nNouvelles depuis : \n",
  },
  {
    reason: "lateness",
    label: "Retards répétés",
    icon: "ph-clock-countdown",
    roles: EVERYONE,
    target: "player",
    targetRequired: true,
    session: true,
    text: "Retard à cette session : \nCombien de fois déjà : \n",
  },
  {
    reason: "cancelled",
    label: "Session non tenue",
    icon: "ph-calendar-x",
    roles: NOT_THE_GM,
    target: "gm",
    targetRequired: true,
    session: true,
    text: "La session n'a pas eu lieu, sans prévenir.\nNouvelles du·de la MJ depuis : \n",
  },
  {
    reason: "behaviour",
    label: "Comportement inapproprié",
    icon: "ph-warning",
    roles: EVERYONE,
    target: "any",
    targetRequired: false,
    session: true,
    text: "Ce qui s'est passé (propos, attitude) :\n\nEst-ce la première fois ? \n",
  },
  {
    reason: "safety",
    label: "Limite franchie, malaise",
    icon: "ph-hand-palm",
    roles: EVERYONE,
    target: "any",
    targetRequired: false,
    session: true,
    text: "Ce qui m'a mis·e mal à l'aise :\n\nUn outil de sécurité était-il en place, a-t-il été respecté ? \n",
  },
  {
    reason: "listing",
    label: "Annonce trompeuse",
    icon: "ph-megaphone-simple",
    roles: NOT_THE_GM,
    target: "none",
    targetRequired: false,
    session: false,
    text: "Ce qui ne correspond pas à l'annonce :\n",
  },
  {
    reason: "other",
    label: "Autre",
    icon: "ph-dots-three",
    roles: EVERYONE,
    target: "any",
    targetRequired: false,
    session: true,
    text: "",
  },
];

/** The reporter's place at the table, as the admins will read it. */
export const ROLE_LABELS: Record<ReporterRole, string> = { gm: "MJ", player: "Joueur·euse", admin: "Admin" };

export interface AlertTable {
  gm: Person;
  players: Person[];
  sessions: Session[];
}

/**
 * The people a template may be about, the reporter left out.
 *
 * @param template - The template picked.
 * @param table - The game's GM, players and sessions.
 * @param meId - The reporter's id.
 * @returns The GM and/or players, in roster order.
 */
export function targetsFor(template: AlertTemplate, table: AlertTable, meId: string): Person[] {
  const gm = template.target === "gm" || template.target === "any" ? [table.gm] : [];
  const players = template.target === "player" || template.target === "any" ? table.players : [];
  return [...gm, ...players].filter((person) => person.id !== meId);
}

/**
 * The templates a reporter may pick: their role allows it, and someone is left
 * to report when one is required.
 *
 * @param role - The reporter's role in the game.
 * @param table - The game's GM, players and sessions.
 * @param meId - The reporter's id.
 * @returns The templates, in display order.
 */
export function templatesFor(role: ReporterRole, table: AlertTable, meId: string): AlertTemplate[] {
  return ALERT_TEMPLATES.filter(
    (template) =>
      template.roles.includes(role) &&
      (!template.targetRequired || targetsFor(template, table, meId).length > 0),
  );
}

/**
 * The session a report most likely concerns: the last one that has started,
 * else the next one.
 *
 * @param sessions - The game's sessions.
 * @param now - The current instant.
 * @returns Its id, or null without sessions.
 */
export function defaultSessionId(sessions: Session[], now: Date = new Date()): number | null {
  const sorted = [...sessions].sort((a, b) => a.start.localeCompare(b.start));
  const started = sorted.filter((session) => new Date(session.start) <= now);
  return (started.at(-1) ?? sorted[0])?.id ?? null;
}

/**
 * A session in a select or the preview.
 *
 * @param session - The session.
 * @returns E.g. "samedi 05/12/2026, 20:30".
 */
export function sessionLabel(session: Session): string {
  return `${formatSessionDay(session.start)}, ${formatTime(session.start)}`;
}

/**
 * Whether the message is still a template's untouched text (or empty), so
 * picking another template may replace it.
 *
 * @param message - The message typed so far.
 * @returns True when nothing of the reporter's own would be lost.
 */
export function isUntouched(message: string): boolean {
  return message.trim() === "" || ALERT_TEMPLATES.some((template) => template.text === message);
}

export interface AlertDraft {
  reason: AlertReason | null;
  targetId: string;
  sessionId: number | null;
  message: string;
}

/**
 * The body of `POST /games/{slug}/alert/`.
 *
 * @param draft - What the reporter filled in.
 * @returns The message trimmed, and only the details given.
 */
export function alertBody(draft: AlertDraft): Schemas["GameAlert"] {
  return {
    message: draft.message.trim(),
    reason: draft.reason,
    target_id: draft.targetId || null,
    session_id: draft.sessionId,
  };
}
