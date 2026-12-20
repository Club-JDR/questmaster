/**
 * The admin's raw games editor: every column as stored (`AdminGameWrite`),
 * the values offered by its selects, and its form ↔ API conversion.
 */

import type { Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

export type AdminGame = Schemas["AdminGame"];
type Write = Schemas["AdminGameWrite"];

// The stored values (config/constants.py), shown as is: this is the raw editor.
export const GAME_TYPES = ["oneshot", "campaign"] as const;
export const GAME_STATUSES = ["draft", "open", "closed", "archived"] as const;

/** A game's type and status as the admin lists show them, worded like their search (`statut:complète`). */
export const GAME_TYPE_LABELS: Record<(typeof GAME_TYPES)[number], string> = {
  oneshot: "One-shot",
  campaign: "Campagne",
};
export const GAME_STATUS_LABELS: Record<(typeof GAME_STATUSES)[number], string> = {
  draft: "Brouillon",
  open: "Ouverte",
  closed: "Complète",
  archived: "Archivée",
};
export const XP_LEVELS = ["all", "beginners", "seasoned"] as const;
export const CHARACTERS = ["with_gm", "self", "pregen", "choice"] as const;
export const FREQUENCIES = ["weekly", "bi-weekly", "monthly", "other"] as const;
export const RESTRICTIONS = ["all", "16+", "18+"] as const;

export const CLASSIFICATION = [
  { key: "action", label: "Action" },
  { key: "investigation", label: "Investigation" },
  { key: "interaction", label: "Interaction" },
  { key: "horror", label: "Horreur" },
] as const;

export const AMBIENCES = [
  { key: "chill", label: "Décontractée" },
  { key: "serious", label: "Sérieuse" },
  { key: "comic", label: "Comique" },
  { key: "epic", label: "Épique" },
] as const;

type Classification = Record<(typeof CLASSIFICATION)[number]["key"], number>;
type Ambience = (typeof AMBIENCES)[number]["key"];

export interface AdminGameForm {
  name: string;
  slug: string;
  type: Write["type"];
  status: Write["status"];
  gmId: string;
  specialEventId: number | "";
  systemId: number | "";
  vttId: number | "";
  length: string;
  sessionLength: number;
  /** `datetime-local`, Paris wall clock (the API reads it so). */
  date: string;
  /** "" while unset, like `characters`. */
  frequency: NonNullable<Write["frequency"]>;
  partySize: number;
  partySelection: boolean;
  candidateLimit: number | "";
  openToViewers: boolean;
  xp: NonNullable<Write["xp"]>;
  characters: NonNullable<Write["characters"]>;
  restriction: Write["restriction"];
  restrictionTags: string;
  description: string;
  complement: string;
  classification: Classification;
  ambience: Ambience[];
  img: string;
  channel: string;
  msgId: string;
  role: string;
}

/**
 * The form's values from the stored game.
 *
 * @param game - The game, as `GET /admin/games/<id>/` returns it.
 * @returns The form.
 */
export function toAdminGameForm(game: AdminGame): AdminGameForm {
  const classification = (game.classification ?? {}) as Partial<Classification>;
  return {
    name: game.name,
    slug: game.slug,
    type: game.type,
    status: game.status,
    gmId: game.gm_id,
    specialEventId: game.special_event_id ?? "",
    systemId: game.system_id,
    vttId: game.vtt_id ?? "",
    length: game.length,
    sessionLength: game.session_length ?? 1,
    date: toParisInput(game.date),
    frequency: game.frequency ?? "",
    partySize: game.party_size,
    partySelection: game.party_selection,
    candidateLimit: game.candidate_limit ?? "",
    openToViewers: game.open_to_viewers,
    xp: game.xp ?? "all",
    characters: game.characters ?? "",
    restriction: game.restriction,
    restrictionTags: game.restriction_tags ?? "",
    description: game.description,
    complement: game.complement ?? "",
    classification: {
      action: classification.action ?? 0,
      investigation: classification.investigation ?? 0,
      interaction: classification.interaction ?? 0,
      horror: classification.horror ?? 0,
    },
    ambience: [...(game.ambience ?? [])],
    img: game.img ?? "",
    channel: game.channel ?? "",
    msgId: game.msg_id ?? "",
    role: game.role ?? "",
  };
}

/**
 * The `PATCH /admin/games/<id>/` body: every column, blanks as null.
 *
 * @param form - The form's values.
 * @returns The body.
 */
export function adminGameBody(form: AdminGameForm): Write {
  const blank = (value: string) => value.trim() || null;
  return {
    name: form.name.trim(),
    slug: form.slug.trim(),
    type: form.type,
    status: form.status,
    gm_id: form.gmId,
    special_event_id: form.specialEventId === "" ? null : form.specialEventId,
    system_id: form.systemId === "" ? undefined : form.systemId,
    vtt_id: form.vttId === "" ? null : form.vttId,
    length: form.length.trim(),
    session_length: form.sessionLength,
    date: form.date,
    frequency: form.frequency || null,
    party_size: form.partySize,
    party_selection: form.partySelection,
    candidate_limit: form.partySelection && form.candidateLimit !== "" ? form.candidateLimit : null,
    open_to_viewers: form.openToViewers,
    xp: form.xp,
    characters: form.characters || null,
    restriction: form.restriction,
    restriction_tags: blank(form.restrictionTags),
    description: form.description,
    complement: blank(form.complement),
    classification: { ...form.classification },
    ambience: [...form.ambience],
    img: blank(form.img),
    channel: blank(form.channel),
    msg_id: blank(form.msgId),
    role: blank(form.role),
  };
}

/** Wordings of the fields the API may refuse. */
export const ADMIN_GAME_ERRORS: Record<string, string> = {
  gm_id: "Cette personne n'existe pas.",
  slug: "Le slug ne peut contenir que des minuscules, des chiffres et des tirets.",
  name: "Le nom est obligatoire.",
  date: "La date est invalide.",
  img: "L'image doit être une adresse.",
};

/** Roster refusals (`PUT`/`DELETE /admin/games/<id>/players/<user>/`), by code. */
export const ROSTER_ERRORS: Record<string, string> = {
  NOT_A_PLAYER: "Cette personne n'est pas un·e joueur·euse sur le Discord.",
  GM_CANNOT_REGISTER: "Le ou la MJ ne peut pas s'inscrire à sa propre partie.",
  DUPLICATE_REGISTRATION: "Cette personne est déjà inscrite à cette partie.",
  NOT_REGISTERED: "Cette personne n'est pas inscrite à cette partie.",
};

/** Badge refusals (`POST /games/<slug>/trophies/award|revoke/`), by code. */
export const TROPHY_ERRORS: Record<string, string> = {
  VALIDATION_ERROR: "L'annonce doit être archivée.",
  TROPHIES_ALREADY_AWARDED: "Les badges ont déjà été distribués pour cette annonce.",
  TROPHIES_NOT_AWARDED: "Les badges n'ont pas été distribués pour cette annonce.",
  TROPHY_AWARD_FAILED: "Certains badges n'ont pas pu être distribués. Veuillez réessayer.",
};
