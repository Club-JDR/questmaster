/**
 * The news articles' templates (`/admin/site/templates/`): the form ↔ API conversion, the
 * placeholders offered, the months an article may be about, and the refusals' wordings.
 */

import { ApiError, type Schemas } from "@shared/api/client";
import { toParisInput } from "@shared/format";

import type { SitePost } from "./site";

export type SitePostTemplate = Schemas["SitePostTemplate"];
export type SitePostFilled = Schemas["SitePostFilled"];

export const TEMPLATES_PATH = "/admin/site/templates/";
/** The service's limits (`POST_TEMPLATE_NAME_MAX_LENGTH` and the title's column). */
export const NAME_MAX = 80;
export const TITLE_MAX = 255;

/** What a template may hold between braces (`POST_TEMPLATE_WORDS`, `POST_TEMPLATE_BLOCKS`). */
export const WORDS = [
  { text: "{mois}", meaning: "le mois, par exemple « novembre »" },
  { text: "{annee}", meaning: "l'année, par exemple « 2026 »" },
];
export const BLOCKS = [
  { text: "{parties_du_mois}", meaning: "les parties jouées dans le mois" },
  { text: "{evenements}", meaning: "les événements spéciaux du mois" },
  { text: "{chiffres_du_mois}", meaning: "les parties, sessions, heures, joueur·euses, MJ et systèmes, en nombres" },
];

export interface PostTemplateForm {
  name: string;
  title: string;
  excerpt: string;
  bodyMd: string;
  coverMediaId: number | null;
  seoTitle: string;
  metaDescription: string;
  focusKeyphrase: string;
  ogImageMediaId: number | null;
  announce: boolean;
  monthly: boolean;
}

/** What a template and an article have in common. */
type Copied = Omit<SitePostFilled, "announce"> & { announce?: boolean };

function copied(source: Copied | null) {
  return {
    title: source?.title ?? "",
    excerpt: source?.excerpt ?? "",
    bodyMd: source?.body_md ?? "",
    coverMediaId: source?.cover_media_id ?? null,
    seoTitle: source?.seo_title ?? "",
    metaDescription: source?.meta_description ?? "",
    focusKeyphrase: source?.focus_keyphrase ?? "",
    ogImageMediaId: source?.og_image_media_id ?? null,
    announce: source?.announce ?? false,
  };
}

/**
 * The form's values: from a template, or blank.
 *
 * @param template - The edited template, or null.
 * @returns The form.
 */
export function toTemplateForm(template: SitePostTemplate | null): PostTemplateForm {
  return { name: template?.name ?? "", monthly: template?.monthly ?? false, ...copied(template) };
}

/**
 * What a new template takes from an article.
 *
 * @param post - The article, as saved.
 * @returns The form's values but the name, to choose.
 */
export function fromPost(post: SitePost): Partial<PostTemplateForm> {
  return copied({
    ...post,
    seo_title: post.seo_title ?? null,
    meta_description: post.meta_description ?? null,
    focus_keyphrase: post.focus_keyphrase ?? null,
    og_image_media_id: post.og_image_media_id ?? null,
  });
}

/**
 * The article form's values a filled template sets; the others (slug, status, date) stay.
 *
 * @param filled - The `/filled/` answer.
 * @returns The values to merge into the form.
 */
export function fromFilled(filled: SitePostFilled) {
  return copied(filled);
}

/** The `POST`/`PUT /site/post-templates/` body. */
export function templateBody(form: PostTemplateForm): Schemas["SitePostTemplateInput"] {
  const blank = (value: string) => value.trim() || null;
  return {
    name: form.name.trim(),
    title: form.title.trim(),
    excerpt: blank(form.excerpt),
    body_md: form.bodyMd,
    cover_media_id: form.coverMediaId,
    seo_title: blank(form.seoTitle),
    meta_description: blank(form.metaDescription),
    focus_keyphrase: blank(form.focusKeyphrase),
    og_image_media_id: form.ogImageMediaId,
    announce: form.announce,
    monthly: form.monthly,
  };
}

const monthName = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" });
const PAST_MONTHS = 12;

/**
 * The months an article may be about: the current one in Paris, then the twelve before.
 *
 * @param now - The current instant.
 * @returns Each month's `YYYY-MM` and name, the latest first.
 */
export function monthChoices(now: Date = new Date()): { value: string; label: string }[] {
  const [year, month] = toParisInput(now.toISOString()).split("-").map(Number) as [number, number];
  return Array.from({ length: PAST_MONTHS + 1 }, (_, back) => {
    const day = new Date(Date.UTC(year, month - 1 - back, 1));
    return { value: day.toISOString().slice(0, 7), label: monthName.format(day) };
  });
}

/** Wordings of the fields the service may refuse. */
export const TEMPLATE_ERRORS: Record<string, string> = {
  name: `Donnez au modèle un nom qui n'existe pas déjà, de ${NAME_MAX} caractères au maximum.`,
  title: `Le titre est obligatoire, de ${TITLE_MAX} caractères au maximum.`,
  cover_media_id: "L'image de couverture doit être une image de la médiathèque.",
  og_image_media_id: "L'image de partage doit être une image de la médiathèque.",
};

const FIELD_NAMES: Record<string, string> = {
  title: "le titre",
  excerpt: "le chapeau",
  body_md: "le contenu",
  seo_title: "le titre SEO",
  meta_description: "la méta-description",
  focus_keyphrase: "l'expression clé",
};

/**
 * The wording of a placeholder the service does not know there.
 *
 * @param failure - What the save threw.
 * @returns The message, or null for another refusal.
 */
export function placeholderRefusal(failure: unknown): string | null {
  if (!(failure instanceof ApiError) || failure.code !== "UNKNOWN_PLACEHOLDER") return null;
  const { field, placeholder } = failure.details;
  const where = FIELD_NAMES[String(field)] ?? "le modèle";
  if (BLOCKS.some((block) => block.text === placeholder))
    return `${placeholder} ne va que dans le contenu : retirez-le d'ici (${where}).`;
  return `${placeholder} n'est pas un repère connu (${where}) : corrigez-le, ou retirez les accolades.`;
}
