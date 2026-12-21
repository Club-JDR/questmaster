/**
 * The game form's rules and wording: its option lists, its starting values for each mode, the body it sends
 * and what it says once saved. Kept out of the components so they can be tested.
 */

import { ApiError, type Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

import { actionError } from "./gameDetails";

export type GameDetail = Schemas["GameDetail"];
export type GameFormDefaults = Schemas["GameFormDefaults"];
export type GameWrite = Schemas["GameWrite"];

/** New game, edit, clone (a new game from another), "One-shot ponctuel". */
export type GameFormMode = "new" | "edit" | "clone" | "branch";

/** The submit buttons: save as a draft, open without announcing, publish on Discord. */
export type GameFormAction = "draft" | "open-silent" | "open";

type Restriction = GameWrite["restriction"];
type Xp = GameWrite["xp"];
type Characters = GameWrite["characters"];
type Ambience = NonNullable<GameWrite["ambience"]>[number];

// ── Options ─────────────────────────────────────────────────────────────────

export const LENGTH_OPTIONS: [value: string, label: string][] = [
  ["1 session", "1"],
  ["2 sessions", "2"],
  ["3 sessions", "3"],
  ["~5 sessions", "5"],
  ["~10 sessions", "~10"],
  ["10+ sessions", "10+"],
  ["20+ sessions", "20+"],
];

export const FREQUENCY_OPTIONS: [value: string, label: string][] = [
  ["weekly", "Hebdomadaire"],
  ["bi-weekly", "Une semaine sur deux"],
  ["monthly", "Mensuelle"],
  ["other", "Autre"],
];

export const XP_OPTIONS: [value: Xp, label: string][] = [
  ["all", "Débutants bienvenus"],
  ["beginners", "Réservé aux débutants"],
  ["seasoned", "Interdit aux débutants"],
];

export const CHARACTER_OPTIONS: [value: Characters, label: string][] = [
  ["with_gm", "Avec le·a MJ"],
  ["self", "Seul·e"],
  ["pregen", "Prétirés"],
  ["choice", "Au choix"],
];

export const AMBIENCE_OPTIONS: { value: Ambience; label: string; icon: string }[] = [
  { value: "chill", label: "Décontractée", icon: "ph-couch" },
  { value: "serious", label: "Sérieuse", icon: "ph-book-open-text" },
  { value: "comic", label: "Comique", icon: "ph-mask-happy" },
  { value: "epic", label: "Épique", icon: "ph-sword" },
];

export const RESTRICTION_OPTIONS: {
  value: Restriction;
  label: string;
  icon: string;
  classes: string;
}[] = [
  { value: "all", label: "Tout public", icon: "ph-seal-check", classes: "has-[:checked]:color-oneshot" },
  { value: "16+", label: "16+", icon: "ph-seal-warning", classes: "has-[:checked]:color-16plus" },
  { value: "18+", label: "18+", icon: "ph-seal-warning", classes: "has-[:checked]:color-18plus" },
];

export const CLASSIFICATION_AXES = [
  ["action", "Action"],
  ["investigation", "Investigation"],
  ["interaction", "Interaction"],
  ["horror", "Horreur"],
] as const;
export type ClassificationAxis = (typeof CLASSIFICATION_AXES)[number][0];

/** A classification slider's value (0–2) in words. */
export const CLASSIFICATION_LEVELS = ["Absent", "Mineur", "Majeur"] as const;

export const PLACEHOLDER_IMG = "/static/img/placeholder.jpeg";

// ── Values ──────────────────────────────────────────────────────────────────

/** What the form edits. Selects hold ids as strings ("" = none). */
export interface GameFormValues {
  name: string;
  /** "oneshot", "campaign", or "event-<id>" for a special event (a one-shot). */
  kind: string;
  system: string;
  vtt: string;
  /** Europe/Paris wall clock, "YYYY-MM-DDTHH:MM" (a `datetime-local` value). */
  date: string;
  length: string;
  sessionLength: number;
  frequency: string;
  partySize: number;
  partySelection: boolean;
  /** Applicants after which the registrations close; "" without a limit. */
  candidateLimit: number | "";
  openToViewers: boolean;
  xp: Xp;
  characters: Characters;
  description: string;
  complement: string;
  restriction: Restriction;
  restrictionTags: string;
  classification: Record<ClassificationAxis, number>;
  ambience: Ambience[];
  img: string;
}

function idString(id: number | null | undefined): string {
  return id == null ? "" : String(id);
}

function noClassification(): Record<ClassificationAxis, number> {
  return { action: 0, investigation: 0, interaction: 0, horror: 0 };
}

/** Today at 20:30, Paris time: the date a new game starts with. */
export function defaultGameDate(now: Date = new Date()): string {
  return `${toParisInput(now.toISOString()).slice(0, 10)}T20:30`;
}

/**
 * A new game's values (also "One-shot ponctuel"): the resolved defaults, and
 * nothing of any other game.
 */
export function valuesFromDefaults(defaults: GameFormDefaults, now: Date = new Date()): GameFormValues {
  return {
    name: "",
    kind: defaults.type,
    system: idString(defaults.system_id),
    vtt: idString(defaults.vtt_id),
    date: defaultGameDate(now),
    length: LENGTH_OPTIONS[0]![0],
    sessionLength: defaults.session_length,
    frequency: "",
    partySize: defaults.party_size,
    partySelection: defaults.party_selection,
    candidateLimit: "",
    openToViewers: false,
    xp: defaults.xp,
    characters: defaults.characters,
    description: defaults.description,
    complement: defaults.complement,
    restriction: "all",
    restrictionTags: "",
    classification: noClassification(),
    ambience: [...defaults.ambience],
    img: "",
  };
}

/** An existing game's values (edit, clone): the game's own, never the user's defaults. */
export function valuesFromGame(game: GameDetail): GameFormValues {
  const classification = noClassification();
  for (const [axis] of CLASSIFICATION_AXES) classification[axis] = game.classification?.[axis] ?? 0;
  return {
    name: game.name,
    kind: game.special_event_id ? `event-${game.special_event_id}` : game.type,
    system: idString(game.system_id),
    vtt: idString(game.vtt_id),
    date: toParisInput(game.date),
    length: game.length,
    sessionLength: game.session_length ?? 0,
    frequency: game.frequency ?? "",
    partySize: game.party_size,
    partySelection: game.party_selection,
    candidateLimit: game.candidate_limit ?? "",
    openToViewers: game.open_to_viewers,
    xp: game.xp ?? "all",
    characters: game.characters ?? "with_gm",
    description: game.description,
    complement: game.complement ?? "",
    restriction: game.restriction,
    restrictionTags: game.restriction_tags ?? "",
    classification,
    ambience: [...(game.ambience ?? [])],
    img: game.img ?? "",
  };
}

/** The `POST /games/` / `PATCH /games/{slug}/` body. */
export function toPayload(values: GameFormValues): GameWrite {
  const event = /^event-(\d+)$/.exec(values.kind);
  return {
    name: values.name.trim(),
    type: event ? "oneshot" : (values.kind as GameWrite["type"]),
    special_event_id: event ? Number(event[1]) : null,
    system_id: Number(values.system),
    vtt_id: values.vtt ? Number(values.vtt) : null,
    description: values.description,
    restriction: values.restriction,
    restriction_tags: values.restrictionTags.trim() || null,
    party_size: values.partySize,
    party_selection: values.partySelection,
    candidate_limit: values.partySelection && values.candidateLimit !== "" ? values.candidateLimit : null,
    open_to_viewers: values.openToViewers,
    xp: values.xp,
    date: values.date,
    length: values.length,
    session_length: values.sessionLength,
    frequency: (values.frequency || null) as GameWrite["frequency"],
    characters: values.characters,
    classification: { ...values.classification },
    ambience: [...values.ambience],
    complement: values.complement.trim() ? values.complement : null,
    img: values.img.trim() || null,
  };
}

/** Active events, plus the edited game's own (it may have ended since). */
export function offeredEvents(
  events: Schemas["SpecialEvent"][],
  game: Pick<GameDetail, "special_event"> | null,
): Schemas["SpecialEvent"][] {
  const offered = events.filter((event) => event.active);
  const own = game?.special_event;
  if (own && !offered.some((event) => event.id === own.id)) offered.push(own);
  return offered;
}

/** What changed, as a partial `PATCH /games/{slug}/` body (the rest keeps its value). */
export function changedPayload(values: GameFormValues, original: GameFormValues): Partial<GameWrite> {
  const before = toPayload(original);
  return Object.fromEntries(
    Object.entries(toPayload(values)).filter(
      ([key, value]) => JSON.stringify(value) !== JSON.stringify(before[key as keyof GameWrite]),
    ),
  );
}

const MOVE_CONFLICT =
  "La première session chevaucherait une autre session de la partie : décochez son déplacement ou changez la date.";
const LIMIT_TOO_LOW = "Le maximum de candidatures ne peut pas être inférieur au nombre de joueur·euses.";
const SAVE_FAILED = "Une erreur est survenue pendant l'enregistrement de l'annonce.";
const INVALID = "Certaines informations de l'annonce sont invalides : vérifiez le formulaire.";
const INVALID_IMG =
  "Ce lien ne pointe pas vers une image valide : collez le lien direct de l'image.";

/** A refused save, in French. */
export function saveError(failure: unknown): string {
  if (failure instanceof ApiError && failure.code === "VALIDATION_ERROR") {
    return failure.details.field === "img" ? INVALID_IMG : INVALID;
  }
  return actionError(failure, SAVE_FAILED, {
    SESSION_CONFLICT: MOVE_CONFLICT,
    CANDIDATE_LIMIT_TOO_LOW: LIMIT_TOO_LOW,
    VIEWING_AS: "Quittez l'incarnation pour publier cette annonce.",
  });
}

// ── Rules ───────────────────────────────────────────────────────────────────

/**
 * Whether a start date is past: publishing would create the first session in
 * the past. The API refuses it too (`PAST_DATE`); this asks first.
 *
 * @param date - Europe/Paris wall clock, "YYYY-MM-DDTHH:MM".
 */
export function isPastDate(date: string, now: Date = new Date()): boolean {
  return !!date && date < toParisInput(now.toISOString());
}

/** A game's first session, as the date's edition sees it. */
export interface FirstSession {
  /** Its start, Europe/Paris wall clock. */
  start: string;
  /** It starts at the announced date: it is moved with it by default. */
  aligned: boolean;
}

/** The first session of an open or closed game, null without one still to come. */
export function upcomingFirstSession(game: GameDetail, now: Date = new Date()): FirstSession | null {
  if (game.status !== "open" && game.status !== "closed") return null;
  const starts = (game.sessions ?? []).map((session) => Date.parse(session.start));
  const first = starts.length ? Math.min(...starts) : 0;
  if (first <= now.getTime()) return null;
  const start = toParisInput(new Date(first).toISOString());
  return { start, aligned: start === toParisInput(game.date) };
}

/** Whether to offer moving the first session to a date just typed (Europe/Paris wall clock). */
export function canMoveFirstSession(
  session: FirstSession | null,
  date: string,
  originalDate: string,
  now: Date = new Date(),
): boolean {
  return !!session && !!date && date !== originalDate && date !== session.start && date > toParisInput(now.toISOString());
}

/**
 * The direct image of an imgur page link (imgur's "grab a link" offers the
 * page): its CDN serves any single image as `.webp`. Albums, galleries,
 * direct links and other sites are left as they are.
 */
export function normalizeImgur(url: string): string {
  const match = /^https?:\/\/(?:www\.|m\.)?imgur\.com\/([A-Za-z0-9]+)\/?$/.exec(url);
  if (!match || ["a", "gallery", "t"].includes(match[1]!)) return url;
  return `https://i.imgur.com/${match[1]}.webp`;
}

const PENDING = " Le salon Discord et l'annonce sont en cours de création.";

/** What the game page says once the form is saved (the views' flashes). */
export function savedMessage(mode: GameFormMode, action: GameFormAction, name: string): string {
  if (mode === "branch") return `One-shot « ${name} » créé.`;
  if (mode === "edit") {
    if (action === "open-silent") return `Annonce modifiée et ouverte.${PENDING}`;
    if (action === "open") return `Annonce modifiée et postée.${PENDING}`;
    return "Annonce modifiée.";
  }
  return action === "draft" ? `Annonce ${name} enregistrée.` : `Annonce ${name} postée.${PENDING}`;
}

export const FORM_TITLES: Record<GameFormMode, { title: string; icon: string }> = {
  new: { title: "Nouvelle annonce", icon: "ph-plus-circle" },
  edit: { title: "Éditer l'annonce", icon: "ph-note-pencil" },
  clone: { title: "Cloner l'annonce", icon: "ph-note-pencil" },
  branch: { title: "One-shot ponctuel", icon: "ph-flow-arrow" },
};
