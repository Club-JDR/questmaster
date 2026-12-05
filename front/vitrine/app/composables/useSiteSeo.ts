/**
 * A page's `<head>`: title, description, canonical URL, social card and
 * robots.
 */
import type { MaybeRefOrGetter } from "vue";

export const SITE_NAME = "Club JDR";
export const DEFAULT_DESCRIPTION =
  "Le Club JDR rassemble des rôlistes de tous horizons autour de parties de jeu de rôle en one-shot et en campagne.";

export interface SeoInput {
  title?: string | null;
  description?: string | null;
  noindex?: boolean;
  /** Absolute URL of the sharing image (defaults to the site's). */
  image?: string | null;
  type?: "website" | "article";
  /** Canonical path, when it is not the route's own (a list's page: `/actualites/?page=2`). */
  path?: string;
}

/**
 * Set the current page's head.
 *
 * @param input - The page's SEO fields, reactive when they load.
 */
export function useSiteSeo(input: MaybeRefOrGetter<SeoInput>): void {
  const siteUrl = useRuntimeConfig().public.siteUrl;
  const route = useRoute();
  const seo = computed(() => toValue(input));
  const url = computed(() => `${siteUrl}${seo.value.path ?? route.path}`);
  const description = computed(() => seo.value.description || DEFAULT_DESCRIPTION);

  useHead({
    title: () => seo.value.title ?? undefined,
    link: [{ rel: "canonical", href: url }],
  });
  useSeoMeta({
    description,
    ogTitle: () => seo.value.title || SITE_NAME,
    ogDescription: description,
    ogType: () => seo.value.type ?? "website",
    ogUrl: url,
    ogImage: () => seo.value.image || `${siteUrl}/img/og-image.jpg`,
    robots: () => (seo.value.noindex ? "noindex" : undefined),
  });
}

/**
 * Add a JSON-LD block (schema.org) to the page's head.
 *
 * @param data - The structured data, reactive when it loads.
 */
export function useJsonLd(data: MaybeRefOrGetter<Record<string, unknown> | null>): void {
  useHead({
    script: () => {
      const value = toValue(data);
      if (!value) return [];
      // "<" escaped: a title holding "</script>" cannot end the block early.
      const json = JSON.stringify(value).replaceAll("<", String.raw`\u003c`);
      return [{ type: "application/ld+json", textContent: json }];
    },
  });
}
