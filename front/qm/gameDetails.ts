/**
 * The game page's rules and wording, kept out of the components so they can be
 * tested.
 */

import { ApiError, type Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

export type GamePage = Schemas["GamePage"];
export type SystemTally = Schemas["SystemTally"];
type PublicUser = Schemas["PublicUser"];

// ── Expected results, shown before the API's answer ─────────────────────────
// The game's status is left to the API: whether the last seat closes it is its rule.

/** The game once someone has signed up (who then no longer follows it). */
export function withPlayer(game: GamePage, user: PublicUser): GamePage {
  if (game.players.some(({ id }) => id === user.id)) return game;
  return { ...withoutViewer(game, user.id), players: [...game.players, user] };
}

/** The game once someone follows it. */
export function withViewer(game: GamePage, user: PublicUser): GamePage {
  if (game.viewers.some(({ id }) => id === user.id)) return game;
  return { ...game, viewers: [...game.viewers, user] };
}

/** The game once someone no longer follows it. */
export function withoutViewer(game: GamePage, userId: string): GamePage {
  return { ...game, viewers: game.viewers.filter(({ id }) => id !== userId) };
}

// ── Labels ──────────────────────────────────────────────────────────────────

export const STATUS_PILLS: Record<GamePage["status"], { label: string; classes: string }> = {
  open: { label: "Ouverte", classes: "color-oneshot" },
  closed: { label: "Complet", classes: "bg-neutral text-neutral-content border-neutral" },
  draft: { label: "Brouillon", classes: "bg-info text-info-content border-info" },
  archived: { label: "Archivée", classes: "bg-error text-error-content border-error" },
};

export const RESTRICTIONS = {
  all: { label: "Tout public", classes: "color-oneshot", icon: "ph-seal-check" },
  "16+": { label: "16+", classes: "color-16plus", icon: "ph-seal-warning" },
  "18+": { label: "18+", classes: "color-18plus", icon: "ph-seal-warning" },
} as const;

export const AMBIENCES: Record<string, { label: string; icon: string }> = {
  chill: { label: "Décontractée", icon: "ph-couch" },
  comic: { label: "Comique", icon: "ph-mask-happy" },
  serious: { label: "Sérieuse", icon: "ph-book-open-text" },
  epic: { label: "Épique", icon: "ph-sword" },
};

/** Classification axes, in the template's two columns. */
export const CLASSIFICATION_COLUMNS: [string, string][][] = [
  [
    ["action", "Action"],
    ["interaction", "Interaction"],
  ],
  [
    ["investigation", "Investigation"],
    ["horror", "Horreur"],
  ],
];

export const FREQUENCIES: Record<string, string> = {
  weekly: "Hebdo.",
  "bi-weekly": "Bimensuelle",
  monthly: "Mensuelle",
};

export function xpLabel(xp: string | null | undefined): string {
  if (xp === "beginners") return "Réservé aux débutants";
  if (xp === "seasoned") return "Interdit aux débutants";
  return "Débutants bienvenus";
}

export function charactersLabel(characters: string | null | undefined): string {
  const labels: Record<string, string> = {
    self: "à faire seul·e",
    with_gm: "à faire avec le·a MJ",
    pregen: "prétirés",
  };
  return `Personnages ${labels[characters ?? ""] ?? "à faire seul·e ou avec le·a MJ"}`;
}

/** Activity entries: label, icon and its colour. */
export const EVENT_ACTIONS: Record<string, { label: string; icon: string; classes: string }> = {
  create: { label: "Création", icon: "ph-plus-circle", classes: "text-success-accent" },
  edit: { label: "Édition", icon: "ph-pencil-simple", classes: "text-info-accent" },
  delete: { label: "Suppression", icon: "ph-trash", classes: "text-error-accent" },
  archive: { label: "Archivage", icon: "ph-archive", classes: "text-base-content/70" },
  "create-session": {
    label: "Session ajoutée",
    icon: "ph-calendar-plus",
    classes: "text-success-accent",
  },
  "edit-session": {
    label: "Session modifiée",
    icon: "ph-calendar-check",
    classes: "text-info-accent",
  },
  "delete-session": {
    label: "Session supprimée",
    icon: "ph-calendar-x",
    classes: "text-error-accent",
  },
  register: { label: "Inscription", icon: "ph-user-plus", classes: "text-success-accent" },
  unregister: { label: "Désinscription", icon: "ph-user-minus", classes: "text-error-accent" },
  alert: { label: "Alerte", icon: "ph-bell-ringing", classes: "text-warning-accent" },
};

/**
 * The GM's tooltip lines for their experience with the system (players: `playerStatsLines`).
 *
 * @param tally - Their one-shots, campaigns and sessions on the system.
 * @returns E.g. ["3 OS", "1 campagne", "12 sessions jouées"].
 */
export function systemStatsLines(tally: SystemTally | undefined): string[] {
  const { oneshots = 0, campaigns = 0, sessions = 0 } = tally ?? {};
  const plural = sessions > 1 ? "s" : "";
  return [
    `${oneshots} OS`,
    `${campaigns} campagne${campaigns > 1 ? "s" : ""}`,
    `${sessions} session${plural} jouée${plural}`,
  ];
}

/** A player's tier on the game's system, from the sessions they played on QM. */
export type ExperienceTier = "new" | "some" | "regular";

/** Sessions on QM from which a player is « Régulier·ère » on a system (a constant, not a setting). */
export const REGULAR_SESSIONS = 10;

/**
 * Each tier's name, icon (Phosphor class with its weight, chosen to read at badge size),
 * legend and badge class (`.xp-tier-*` in main.css): never the declared levels' words
 * (`EXPERIENCE_LEVELS`), never a judgement, QM only knows its own games.
 */
export const EXPERIENCE_TIERS: Record<
  ExperienceTier,
  { name: string; icon: string; legend: string; badge: string }
> = {
  new: { name: "Nouveau·elle sur ce système", icon: "ph-fill ph-plant", legend: "0", badge: "xp-tier-new" },
  some: {
    name: "A déjà joué sur QM",
    icon: "ph-fill ph-sparkle",
    legend: `1 à ${REGULAR_SESSIONS - 1}`,
    badge: "xp-tier-some",
  },
  regular: {
    name: "Régulier·ère sur QM",
    icon: "ph-fill ph-star",
    legend: `${REGULAR_SESSIONS}+`,
    badge: "xp-tier-regular",
  },
};

/** The tier of someone who played `sessions` sessions of the system on QM. */
export function experienceTier(sessions: number): ExperienceTier {
  if (sessions >= REGULAR_SESSIONS) return "regular";
  return sessions > 0 ? "some" : "new";
}

/**
 * A player's tooltip under their name: the tier, their sessions, their games without the zero
 * counts.
 *
 * @param tally - Their one-shots, campaigns and sessions on the system.
 * @param systemName - The game's system.
 * @returns E.g. ["A déjà joué sur QM", "4 sessions de D&D", "1 campagne · 2 one-shots"].
 */
export function playerStatsLines(tally: SystemTally | undefined, systemName: string): string[] {
  const { oneshots = 0, campaigns = 0, sessions = 0 } = tally ?? {};
  const played = sessions
    ? `${sessions} session${sessions > 1 ? "s" : ""} de ${systemName}` // the tier says « sur QM »
    : `Pas encore de session de ${systemName} sur QM`;
  const games = [
    campaigns && `${campaigns} campagne${campaigns > 1 ? "s" : ""}`,
    oneshots && `${oneshots} one-shot${oneshots > 1 ? "s" : ""}`,
  ].filter(Boolean);
  const lines = [EXPERIENCE_TIERS[experienceTier(sessions)].name, played];
  if (games.length) lines.push(games.join(" · "));
  return lines;
}

// ── Sessions and roster ─────────────────────────────────────────────────────

const PLANNED: Record<string, number> = {
  "2 sessions": 2,
  "3 sessions": 3,
  "~5 sessions": 5,
  "~10 sessions": 10,
};
const OPEN_ENDED = new Set(["10+ sessions", "20+ sessions"]);

/** How many sessions a game's announced length plans (0 when not counted). */
export function plannedSessions(length: string): { planned: number; openEnded: boolean } {
  return { planned: PLANNED[length] ?? 0, openEnded: OPEN_ENDED.has(length) };
}

/** The first day a paused campaign may resume by itself: tomorrow in Paris (`YYYY-MM-DD`). */
export function firstReturnDay(now: Date = new Date()): string {
  const day = new Date(`${toParisInput(now.toISOString()).slice(0, 10)}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 1);
  return day.toISOString().slice(0, 10);
}

/**
 * The GM's reminder to schedule the next session of a running campaign (none while paused).
 *
 * @returns The reminder, or null when nothing is missing.
 */
export function sessionNudge(
  game: Pick<GamePage, "status" | "length" | "sessions" | "paused_at">,
): string | null {
  if (game.status === "archived" || game.status === "draft" || game.paused_at) return null;
  const count = game.sessions.length;
  const { planned, openEnded } = plannedSessions(game.length);
  if (count < 1) return null;
  if (openEnded) return "Pensez à planifier la prochaine session !";
  if (planned > 1 && count < planned) {
    return `${count}/${planned} sessions renseignées — pensez à planifier la suite !`;
  }
  return null;
}

/**
 * Whether a game without its Discord announcement may post it: its registrations
 * must be open (a silent opening leaves them closed).
 */
export function canPublish(
  game: Pick<GamePage, "status" | "msg_id" | "discord_sync" | "players" | "party_size">,
): boolean {
  return (
    game.status === "open" &&
    !game.msg_id &&
    game.discord_sync === "done" &&
    game.players.length < game.party_size
  );
}

/** Whether a running game's planned sessions are all scheduled and over (never while paused). */
export function seemsFinished(
  game: Pick<GamePage, "status" | "length" | "sessions" | "paused_at">,
  now: number = Date.now(),
): boolean {
  return (
    !game.paused_at &&
    (game.status === "open" || game.status === "closed") &&
    game.sessions.length > 0 &&
    sessionNudge(game) === null &&
    game.sessions.every((session) => Date.parse(session.end) < now)
  );
}

/**
 * The archive dialog's warning when the sessions do not match the announced length.
 *
 * @returns The warning, or null.
 */
export function archiveWarning(length: string, count: number): string | null {
  const { planned, openEnded } = plannedSessions(length);
  const s = count > 1 ? "s" : "";
  if (openEnded) {
    return count < 10
      ? `Seulement ${count} session${s} renseignée${s}, vérifiez que la partie est bien terminée.`
      : null;
  }
  if (planned <= 1 || count === planned) return null;
  if (count < planned) {
    return `Seulement ${count}/${planned} sessions renseignées, la partie semble incomplète.`;
  }
  return `${count} sessions renseignées pour ${planned} prévues.`;
}

/**
 * Free seats shown after the players: the party size, one more while an open
 * game picks its players (applications keep coming), never fewer than the
 * players already there.
 */
export function emptySlots(
  game: Pick<GamePage, "party_size" | "party_selection" | "status" | "players">,
): number {
  const count = game.players.length;
  let total = game.party_size;
  if (game.party_selection) {
    if (game.status === "open") total = count >= game.party_size ? count + 1 : game.party_size;
    else total = Math.max(count, game.party_size);
  }
  return Math.max(total - count, 0);
}

/**
 * A session's relative badge (the template's inline script).
 *
 * @param start - The session's start (ISO).
 * @param now - The current time.
 * @returns The badge, or null beyond a month; `past` dims the row.
 */
export function sessionBadge(
  start: string,
  now: Date = new Date(),
): { label: string; classes: string; past: boolean } | null {
  const diffMs = new Date(start).getTime() - now.getTime();
  const days = Math.round(diffMs / 86_400_000);
  if (diffMs < 0) return { label: "Passée", classes: "", past: true };
  if (days === 0) return { label: "Aujourd'hui", classes: "badge-success font-bold", past: false };
  if (days === 1) return { label: "Demain", classes: "badge-success font-bold", past: false };
  if (days <= 7) return { label: `Dans ${days}j`, classes: "badge-info", past: false };
  if (days <= 30) return { label: `Dans ${Math.round(days / 7)} sem.`, classes: "", past: false };
  return null;
}

// Wall-clock arithmetic: a "YYYY-MM-DDTHH:MM" value held in a UTC Date, so
// adding a week keeps the time of day across a DST change.
function parseWallClock(value: string): Date {
  const [year = 0, month = 1, day = 1, hour = 0, minute = 0] = (value.match(/\d+/g) ?? []).map(
    Number,
  );
  return new Date(Date.UTC(year, month - 1, day, hour, minute));
}
function formatWallClock(date: Date): string {
  return date.toISOString().slice(0, 16);
}

/**
 * The add-session dialog's default dates: one
 * period after the latest session for a regular campaign, else the announced
 * date (today at that time once it is past); the end one session length later.
 *
 * @returns Europe/Paris wall-clock values for the `datetime-local` inputs.
 */
export function nextSessionDefaults(
  game: Pick<GamePage, "date" | "session_length" | "frequency" | "sessions">,
  now: Date = new Date(),
): { start: string; end: string } {
  // ISO 8601 strings: code-unit order is chronological order (localeCompare would not be).
  const latest = game.sessions
    .map((s) => s.start)
    .sort((a, b) => (a < b ? -1 : Number(a > b)))
    .at(-1);
  let start: Date;
  if (latest && game.frequency && game.frequency !== "other") {
    start = parseWallClock(toParisInput(latest));
    if (game.frequency === "weekly") start.setUTCDate(start.getUTCDate() + 7);
    else if (game.frequency === "bi-weekly") start.setUTCDate(start.getUTCDate() + 14);
    else if (game.frequency === "monthly") start.setUTCMonth(start.getUTCMonth() + 1);
  } else if (new Date(game.date) > now) {
    start = parseWallClock(toParisInput(game.date));
  } else {
    const today = toParisInput(now.toISOString()).slice(0, 10);
    const time = toParisInput(game.date).slice(11);
    start = parseWallClock(`${today}T${time}`);
  }
  const end = new Date(start.getTime() + (game.session_length ?? 0) * 3_600_000);
  return { start: formatWallClock(start), end: formatWallClock(end) };
}

// ── Calendar links ──────────────────────────────────────────────────────────

export interface CalendarEntry {
  title: string;
  description: string;
  start: string;
  end: string;
  url: string;
}

function compactUtc(iso: string): string {
  return new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

function icsEscape(text: string): string {
  return text.replace(/([\\;,])/g, String.raw`\$1`).replaceAll("\n", String.raw`\n`);
}

/**
 * Links adding a session to an agenda: Google, Outlook.com, and an `.ics` file
 * (Apple Calendar, desktop Outlook, anything else).
 */
export function calendarLinks(entry: CalendarEntry): { google: string; outlook: string; ics: string } {
  const google = new URLSearchParams({
    action: "TEMPLATE",
    text: entry.title,
    dates: `${compactUtc(entry.start)}/${compactUtc(entry.end)}`,
    details: `${entry.description}\n${entry.url}`,
    ctz: "Europe/Paris",
  });
  const outlook = new URLSearchParams({
    path: "/calendar/action/compose",
    rru: "addevent",
    subject: entry.title,
    startdt: new Date(entry.start).toISOString(),
    enddt: new Date(entry.end).toISOString(),
    body: `${entry.description}\n${entry.url}`,
  });
  const ics = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Club JDR//QuestMaster//FR",
    "BEGIN:VEVENT",
    `UID:${compactUtc(entry.start)}-${encodeURIComponent(entry.url)}@questmaster`,
    `DTSTAMP:${compactUtc(new Date().toISOString())}`,
    `DTSTART:${compactUtc(entry.start)}`,
    `DTEND:${compactUtc(entry.end)}`,
    `SUMMARY:${icsEscape(entry.title)}`,
    `DESCRIPTION:${icsEscape(entry.description)}`,
    `URL:${entry.url}`,
    "END:VEVENT",
    "END:VCALENDAR",
  ].join("\r\n");
  return {
    google: `https://calendar.google.com/calendar/render?${google}`,
    outlook: `https://outlook.live.com/calendar/0/deeplink/compose?${outlook}`,
    ics: `data:text/calendar;charset=utf-8,${encodeURIComponent(ics)}`,
  };
}

// ── API errors in French ────────────────────────────────────────────────────

const ERROR_MESSAGES: Record<string, string> = {
  GM_CANNOT_REGISTER: "Le·a MJ ne peut pas s'inscrire à sa propre partie.",
  RULES_NOT_ACCEPTED: "Acceptez d'abord le règlement du Club.",
  GM_RULES_NOT_ACCEPTED: "Le ou la MJ de la partie doit d'abord accepter le règlement des MJ.",
  DUPLICATE_REGISTRATION: "Cette personne est déjà inscrite à cette partie.",
  GAME_FULL: "La partie est complète.",
  GAME_CLOSED: "La partie est fermée aux inscriptions.",
  SCHEDULE_CONFLICT: "Vous avez déjà une partie prévue à cette date et heure.",
  SESSION_CONFLICT: "Cette session chevauche une autre session de la partie.",
  FIRST_SESSION_LOCKED:
    "La première session ne peut plus suivre la date de l'annonce : décochez son déplacement ou changez la date.",
  NOT_A_PLAYER: "Cette personne n'est pas un·e joueur·euse sur le Discord.",
  NOT_REGISTERED: "Cette personne n'est pas inscrite à cette partie.",
  GAME_ARCHIVED: "Impossible de gérer les joueur·euses d'une partie archivée.",
  GAME_DRAFT: "Impossible d'ajouter une session à un brouillon. Publiez d'abord l'annonce.",
  PAST_DATE:
    "La date de la partie est dans le passé : la première session serait créée dans le passé. " +
    "Modifiez la date ou confirmez la publication.",
  GAME_POSTING_BLOCKED:
    "Vous n'êtes pas autorisé·e à poster des annonces. Contactez un·e administrateur·rice.",
  REGISTRATIONS_CLOSED: "Les inscriptions sont fermées : ouvrez-les avant de publier l'annonce.",
  PUBLISH_PENDING: "La publication de cette annonce est déjà en cours sur Discord.",
  SETUP_NOT_FAILED: "La création du salon Discord n'a plus besoin d'être relancée.",
  SETUP_RETRY_TOO_SOON: "Un essai vient d'échouer. Réessayez dans quelques minutes.",
  SETUP_RETRIES_EXHAUSTED: "Plus d'essai possible. Contactez un·e administrateur·rice.",
  TYPE_LOCKED: "L'événement spécial d'une annonce publiée ne peut plus changer.",
  INVALID_STATUS: "Le statut de l'annonce ne permet pas cette action.",
  NOT_A_CAMPAIGN: "Seule une campagne peut être mise en pause.",
  INVALID_PAUSE_DATE: "La date de reprise doit être dans le futur.",
  RATE_LIMITED: "Trop de messages en peu de temps. Réessayez dans quelques minutes.",
  INVALID_DURATION: "Durée illisible : écrivez par exemple 3h ou 2h30.",
  DISCORD_API_ERROR: "Discord n'a pas répondu. Réessayez dans un instant.",
  UNAUTHORIZED: "Vous n'êtes pas autorisé·e à faire cette action.",
};

/**
 * A French message for a failed action (the views' flashes).
 *
 * @param error - What the API call threw.
 * @param fallback - The message when the error has no specific wording.
 * @param overrides - Wordings for this action, by error code.
 * @returns The message to show.
 */
export function actionError(
  error: unknown,
  fallback: string,
  overrides: Record<string, string> = {},
): string {
  if (!(error instanceof ApiError)) return fallback;
  return overrides[error.code] ?? ERROR_MESSAGES[error.code] ?? fallback;
}
