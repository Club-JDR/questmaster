/** The game types a Discord category serves (`GAME_TYPES`), and how the admin names them. */

import type { Schemas } from "@shared/api/client";

export type CategoryType = Schemas["Category"]["type"];

export const CATEGORY_TYPE_LABELS: Record<CategoryType, string> = {
  oneshot: "One-shot",
  campaign: "Campagne",
};

export const CATEGORY_TYPES = Object.keys(CATEGORY_TYPE_LABELS) as CategoryType[];
