/**
 * The public site's content in the admin: statuses, the SEO score's badge,
 * and the page/article form ↔ API conversion (`PageWrite`, `PostWrite`).
 */

import type { Schemas } from "@shared/api/client";
import { fromNaiveUtc, toParisInput } from "@shared/format";
import type { SearchField } from "@shared/search/query";

import type { SeoCheck } from "./seoAnalyzer";

export type SitePage = Schemas["SitePage"];
export type SitePost = Schemas["SitePost"];
export type ContentKind = "page" | "post";
export type ContentStatus = SitePage["status"];

export const STATUS_LABELS: Record<ContentStatus, string> = { draft: "Brouillon", published: "Publié" };
export const STATUSES = Object.keys(STATUS_LABELS) as ContentStatus[];

/** The pages' and articles' search filters: `statut:` and `seo:` (the last score). */
export const STATUS_FIELD: SearchField = {
  key: "statut",
  aliases: ["etat", "status"],
  description: "Brouillon ou publié",
  kind: "enum",
  multiple: false,
  values: [
    { value: "draft", label: "brouillon", aliases: ["brouillons", "draft"] },
    { value: "published", label: "publié", aliases: ["publiee", "publies", "published", "en-ligne"] },
  ],
};
export const SEO_FIELD: SearchField = {
  key: "seo",
  aliases: ["score"],
  description: "Le dernier score SEO, de 0 à 100 (sans score : exclu)",
  kind: "number",
};
export const SEO_QUICK = [
  { label: "SEO à revoir", query: "seo:<50", title: "Un score SEO sous 50" },
  { label: "Bon SEO", query: "seo:>=80", title: "Un score SEO d'au moins 80" },
];

/** Where a content may be read on the site: `/actualites/<slug>/`, or the page's parent's slug. */
export const POSTS_PREFIX = "/actualites/";

export type SeoLevel = "good" | "ok" | "bad";

/**
 * The level of an SEO score (`_status.html`): good from 80, to improve from 50.
 *
 * @param score - The 0–100 score.
 * @returns Its level.
 */
export function seoLevel(score: number): SeoLevel {
  if (score >= 80) return "good";
  if (score >= 50) return "ok";
  return "bad";
}

export const SEO_BADGES: Record<SeoLevel, { badge: string; icon: string; said: string }> = {
  good: { badge: "badge-success", icon: "ph-check-circle", said: "bon" },
  ok: { badge: "badge-warning", icon: "ph-warning-circle", said: "à améliorer" },
  bad: { badge: "badge-error", icon: "ph-x-circle", said: "insuffisant" },
};

/** The slug the site derives from a title when the slug is left blank (preview only). */
export function slugPreview(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export interface ContentForm {
  title: string;
  slug: string;
  bodyMd: string;
  status: ContentStatus;
  seoTitle: string;
  metaDescription: string;
  focusKeyphrase: string;
  noindex: boolean;
  ogImageMediaId: number | null;
  // Pages
  parentId: number | null;
  showInMenu: boolean;
  menuLabel: string;
  position: number;
  // Articles
  excerpt: string;
  /** `datetime-local`, Paris wall clock (the API reads it so). */
  publishedAt: string;
  coverMediaId: number | null;
  announce: boolean;
  /** Where, blank for the default channel. */
  announceChannelId: string;
}

/**
 * The form's values: from a page or an article, or blank (a draft).
 *
 * @param content - The edited content, or null.
 * @returns The form.
 */
export function toContentForm(content: SitePage | SitePost | null): ContentForm {
  const page = content && "position" in content ? content : null;
  const post = content && "excerpt" in content ? content : null;
  return {
    title: content?.title ?? "",
    slug: content?.slug ?? "",
    bodyMd: content?.body_md ?? "",
    status: content?.status ?? "draft",
    seoTitle: content?.seo_title ?? "",
    metaDescription: content?.meta_description ?? "",
    focusKeyphrase: content?.focus_keyphrase ?? "",
    noindex: content?.noindex ?? false,
    ogImageMediaId: content?.og_image_media_id ?? null,
    parentId: page?.parent_id ?? null,
    showInMenu: page?.show_in_menu ?? false,
    menuLabel: page?.menu_label ?? "",
    position: page?.position ?? 0,
    excerpt: post?.excerpt ?? "",
    publishedAt: post?.published_at ? toParisInput(fromNaiveUtc(post.published_at)) : "",
    coverMediaId: post?.cover_media_id ?? null,
    announce: post?.announce ?? false,
    announceChannelId: post?.announce_channel_id ?? "",
  };
}

function common(form: ContentForm, seoScore: number) {
  const blank = (value: string) => value.trim() || null;
  return {
    title: form.title.trim(),
    slug: blank(form.slug),
    body_md: form.bodyMd,
    status: form.status,
    seo_title: blank(form.seoTitle),
    meta_description: blank(form.metaDescription),
    focus_keyphrase: blank(form.focusKeyphrase),
    noindex: form.noindex,
    seo_score: seoScore,
    og_image_media_id: form.ogImageMediaId,
  };
}

/** The `POST`/`PUT /site/pages/` body. */
export function pageBody(form: ContentForm, seoScore: number): Schemas["SitePageWrite"] {
  return {
    ...common(form, seoScore),
    parent_id: form.parentId,
    show_in_menu: form.showInMenu,
    menu_label: form.menuLabel.trim() || null,
    position: form.position,
  };
}

/** The `POST`/`PUT /site/posts/` body. */
export function postBody(form: ContentForm, seoScore: number): Schemas["SitePostWrite"] {
  return {
    ...common(form, seoScore),
    excerpt: form.excerpt.trim() || null,
    published_at: form.publishedAt || null,
    cover_media_id: form.coverMediaId,
    announce: form.announce,
    announce_channel_id: form.announceChannelId || null,
  };
}

export type SeoDuplicates = Schemas["SiteSeoCheck"];

/** The `/site/seo-check/` query of a form being typed. */
export function seoCheckQuery(kind: ContentKind, id: number | null, form: ContentForm) {
  const blank = (value: string) => value.trim() || undefined;
  return {
    kind,
    title: form.title.trim(),
    ...(id === null ? {} : { id }),
    ...(kind === "page" && form.parentId !== null ? { parent_id: form.parentId } : {}),
    ...(blank(form.slug) ? { slug: blank(form.slug) } : {}),
    ...(blank(form.seoTitle) ? { seo_title: blank(form.seoTitle) } : {}),
    ...(blank(form.focusKeyphrase) ? { focus_keyphrase: blank(form.focusKeyphrase) } : {}),
  };
}

function named(contents: Schemas["SiteContentRef"][]): string {
  const names = contents.slice(0, 2).map((content) => `« ${content.title} » (${content.path})`);
  return contents.length > 2 ? `${names.join(", ")} et ${contents.length - 2} autre(s)` : names.join(" et ");
}

/**
 * The checks the other contents add to the live analysis: what should be unique to one.
 *
 * @param found - The `/site/seo-check/` answer.
 * @returns A failed check per value another content already uses.
 */
export function duplicateChecks(found: SeoDuplicates): SeoCheck[] {
  const checks: SeoCheck[] = [];
  if (found.slug.length)
    checks.push({ status: "bad", message: `Cette adresse est déjà prise par ${named(found.slug)} : changez le slug.` });
  if (found.seo_title.length)
    checks.push({ status: "bad", message: `Même titre SEO que ${named(found.seo_title)} : distinguez-les.` });
  if (found.focus_keyphrase.length)
    checks.push({
      status: "bad",
      message: `Expression clé déjà visée par ${named(found.focus_keyphrase)} : les deux contenus se concurrencent.`,
    });
  return checks;
}

/** Wordings of the fields the content service may refuse (`_FIELD_MESSAGES`). */
export const CONTENT_FIELD_ERRORS: Record<string, string> = {
  title: "Le titre est obligatoire.",
  slug: "Le slug (adresse) est invalide.",
  status: "Statut inconnu.",
  position: "La position dans le menu doit être un nombre entier.",
  published_at: "La date de publication est invalide.",
  seo_score: "Score SEO invalide.",
  og_image_media_id: "L'image de partage doit être une image de la médiathèque.",
  cover_media_id: "L'image de couverture doit être une image de la médiathèque.",
  source_path: "L'ancienne adresse doit être un chemin du site (commençant par /).",
  target_url: "La destination doit être un chemin (/…) ou une URL http(s).",
  status_code: "Code de redirection non pris en charge.",
  parent_id: "La page parente choisie n'existe pas.",
  announce_channel_id: "Ce salon n'est plus dans la liste des salons où publier : choisissez-en un autre.",
};

/** Wordings by refusal code (`_CODE_MESSAGES`), before the field's. */
export const CONTENT_CODE_ERRORS: Record<string, string> = {
  SLUG_TAKEN: "Ce slug est déjà utilisé par un autre contenu.",
  SLUG_RESERVED: "Ce slug est réservé par le site (actualites, media, apercu…).",
  REDIRECT_LOOP: "Cette redirection tournerait en boucle : la destination ramène à l'ancienne adresse.",
  TAKEN: "Une redirection existe déjà pour cette adresse.",
  PARENT_NESTED: "Une sous-page ne peut pas être page parente : un seul niveau est possible.",
  HAS_CHILDREN: "Cette page a des sous-pages : déplacez-les ou supprimez-les d'abord.",
  ANNOUNCE_NO_CHANNEL: "Choisissez le salon de l'annonce sur Discord : aucun salon par défaut n'est réglé.",
  PUBLISH_REQUIRED: "Ce contenu est en ligne : seul·e une personne pouvant publier le contenu du site peut le modifier.",
};
