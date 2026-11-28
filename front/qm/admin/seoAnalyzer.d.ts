/**
 * Types of `seoAnalyzer.js`: the live SEO checklist of the site editor
 * (Yoast-like, adapted to French, run in the browser).
 */

export type SeoStatus = "good" | "ok" | "bad";

export interface SeoCheck {
  status: SeoStatus;
  message: string;
}

export interface SeoInput {
  kind: "page" | "post";
  title: string;
  seoTitle: string;
  metaDescription: string;
  excerpt: string;
  slug: string;
  keyphrase: string;
  body: string;
  hasShareImage: boolean;
  siteUrl: string;
}

export const SEO_TITLE_MAX: number;
export const SEO_TITLE_MIN: number;
export const META_MIN: number;
export const META_MAX: number;

export function normalize(text: string): string;
export function analyze(input: SeoInput): { score: number; results: SeoCheck[] };
export function scoreOf(results: SeoCheck[]): number;
