/**
 * Gratitude letters: what their pages share (dates, statuses, errors in French).
 * A campaign (« Lettres de gratitude 2027 », a Valentine's Day) opens for
 * writing, closes, then its letters are delivered all at once; in a moderated
 * one, only those an admin approved.
 */

import type { Schemas } from "@shared/api/client";

import { actionError } from "./gameDetails";

export type Campaign = Schemas["GratitudeCampaign"];
export type Letter = Schemas["Letter"];
export type CampaignStatus = Campaign["status"];
export type LetterStatus = Letter["status"];

export const LETTER_MAX = 2000;
export const INTRO_MAX = 2000;

const DAY = new Intl.DateTimeFormat("fr-FR", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "Europe/Paris",
});
const DAY_TIME = new Intl.DateTimeFormat("fr-FR", {
  day: "numeric",
  month: "long",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Paris",
});

/** "24 décembre 2027". */
export const longDay = (iso: string) => DAY.format(new Date(iso));
/** "24 décembre à 18:00". */
export const dayAndTime = (iso: string) => DAY_TIME.format(new Date(iso));

export const CAMPAIGN_STATUS_LABELS: Record<CampaignStatus, string> = {
  upcoming: "À venir",
  open: "Ouverte",
  closed: "Écriture close",
  delivered: "Distribuée",
};

export const LETTER_STATUS_LABELS: Record<LetterStatus, string> = {
  pending: "À valider",
  approved: "Validée",
  rejected: "Refusée",
};

/** What a campaign's page says of its moment. */
export function campaignMoment(campaign: Campaign): string {
  switch (campaign.status) {
    case "upcoming":
      return `L'écriture ouvre le ${longDay(campaign.opens_at)}.`;
    case "open":
      return `Écrivez vos lettres jusqu'au ${longDay(campaign.closes_at)} ; elles seront distribuées le ${longDay(campaign.delivers_at)}.`;
    case "closed":
      return `L'écriture est close : les lettres seront distribuées le ${longDay(campaign.delivers_at)}.`;
    default:
      return `Les lettres ont été distribuées le ${longDay(campaign.delivered_at ?? campaign.delivers_at)}.`;
  }
}

/** What becomes of a letter one wrote, in the writer's words. */
export function letterFate(letter: Letter, campaign: Campaign): string {
  if (letter.status === "rejected") return "Refusée par les admins : elle ne sera pas distribuée.";
  if (campaign.status === "delivered") {
    return letter.status === "approved" ? "Distribuée." : "En attente de validation par les admins.";
  }
  if (letter.status === "pending") return "En attente de validation par les admins.";
  return campaign.moderated ? "Validée : elle sera distribuée." : "Elle sera distribuée avec les autres.";
}

/** A letter write's failure, in French. */
export function letterError(error: unknown, fallback: string): string {
  return actionError(error, fallback, {
    CAMPAIGN_NOT_OPEN: "L'écriture des lettres est close pour cette campagne.",
    INVALID_RECEIVER: "Les lettres s'adressent à un autre membre du club.",
    ANONYMOUS_NOT_ALLOWED: "Les lettres de cette campagne sont signées.",
    LETTER_LIMIT_REACHED: "Vous avez écrit toutes les lettres que permet cette campagne.",
    LETTER_ALREADY_WRITTEN: "Vous avez déjà écrit à ce membre : modifiez votre lettre.",
    MESSAGE_REQUIRED: "Écrivez quelques mots.",
    MESSAGE_TOO_LONG: `La lettre dépasse ${LETTER_MAX} caractères.`,
    RATE_LIMITED: "Trop de lettres d'un coup : réessayez dans quelques minutes.",
    VIEWING_AS: "Les lettres d'un membre ne s'écrivent pas en l'incarnant.",
    NOT_FOUND: "Cette lettre ou ce membre n'existe plus.",
  });
}

/** An admin's action on a campaign or a letter, failed, in French. */
export function campaignAdminError(error: unknown, fallback: string): string {
  return actionError(error, fallback, {
    CAMPAIGN_NOT_CLOSED: "Les lettres se distribuent une fois l'écriture close, et une seule fois.",
    CAMPAIGN_DELIVERED: "Les lettres sont distribuées : la validation ne peut plus changer.",
    NOT_MODERATED: "Cette campagne ne demande pas de validation.",
    RESOURCE_IN_USE: "Des lettres ont été écrites dans cette campagne : elle ne peut pas être supprimée.",
  });
}
