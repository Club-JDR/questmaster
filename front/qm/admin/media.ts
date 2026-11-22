/** The media library's refusals, in French (`MediaService`'s fields and codes). */

import { ApiError } from "@shared/api/client";

import { adminError } from "./lists";

const BY_FIELD: Record<string, string> = {
  file: "Le fichier n'est pas une image (JPEG, PNG, WebP, GIF, AVIF) ou un PDF valide.",
  alt_text: "Décrivez l'image (texte alternatif) ou cochez « image décorative ».",
};

const BY_CODE: Record<string, string> = {
  TOO_LARGE: "Le fichier est trop volumineux.",
  PIXELS: "L'image est trop grande (40 mégapixels maximum).",
};

/** A used media cannot be deleted (`ResourceInUseError`). */
export const MEDIA_IN_USE = "Ce média est utilisé (page, actualité, système ou VTT) : retirez-le d'abord.";

/**
 * The French message for a refused upload or description.
 *
 * @param error - What the API call threw.
 * @returns The message.
 */
export function mediaError(error: unknown): string {
  if (error instanceof ApiError && BY_CODE[error.code]) return BY_CODE[error.code]!;
  return adminError(error, BY_FIELD, "Les informations saisies sont invalides.", MEDIA_IN_USE);
}
