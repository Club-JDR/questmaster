/**
 * The head of an editable page or a news article, from its SEO fields; a
 * preview is never indexed.
 */
import type { Ref } from "vue";
import type { Site } from "~/composables/usePublicApi";

/**
 * Head of an editable page.
 *
 * @param page - The loaded page (null until then).
 * @param preview - Whether it is shown from a signed preview link.
 */
export function usePageHead(page: Ref<Site["PublicPage"] | null | undefined>, preview = false) {
  useSiteSeo(() => ({
    title: page.value?.seo.title,
    description: page.value?.seo.description,
    noindex: preview || page.value?.seo.noindex,
    image: page.value?.seo.image?.src,
  }));
}

/**
 * Head of a news article, with its Article structured data.
 *
 * @param post - The loaded article (null until then).
 * @param preview - Whether it is shown from a signed preview link.
 */
export function usePostHead(post: Ref<Site["PublicPost"] | null | undefined>, preview = false) {
  const siteUrl = useRuntimeConfig().public.siteUrl;
  const route = useRoute();
  useSiteSeo(() => ({
    title: post.value?.seo.title,
    description: post.value?.seo.description,
    noindex: preview || post.value?.seo.noindex,
    image: post.value?.seo.image?.src,
    type: "article",
  }));
  useJsonLd(() => {
    const value = post.value;
    if (!value) return null;
    return {
      "@context": "https://schema.org",
      "@type": "Article",
      headline: value.title,
      description: value.seo.description,
      datePublished: value.published_at,
      dateModified: value.updated_at,
      author: value.author
        ? { "@type": "Person", name: value.author }
        : { "@type": "Organization", name: SITE_NAME },
      publisher: { "@type": "Organization", name: SITE_NAME, url: `${siteUrl}/` },
      image: value.seo.image?.src ?? null,
      mainEntityOfPage: `${siteUrl}${route.path}`,
    };
  });
}
