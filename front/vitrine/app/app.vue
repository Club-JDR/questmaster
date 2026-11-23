<script setup lang="ts">
/**
 * Site-wide head (title template, illustration, Organization JSON-LD) and
 * frame. Each page sets its own title, description and social card
 * (`useSiteSeo`).
 */
const siteUrl = useRuntimeConfig().public.siteUrl;
const layout = await useSiteLayout();

useHead({
  titleTemplate: (title) => (title ? `${title} · ${SITE_NAME}` : SITE_NAME),
  style: [
    {
      // The fixed illustration behind the panels, sized to the screen.
      textContent: [
        ':root { --illustration: url("/img/illustration-1920.webp"); }',
        '@media (max-width: 1280px) { :root { --illustration: url("/img/illustration-1280.webp"); } }',
        '@media (max-width: 768px) { :root { --illustration: url("/img/illustration-768.webp"); } }',
      ].join("\n"),
    },
  ],
});

useJsonLd(() => ({
  "@context": "https://schema.org",
  "@type": "Organization",
  name: SITE_NAME,
  url: `${siteUrl}/`,
  logo: `${siteUrl}/brand/logo-256.webp`,
  sameAs: [
    layout.value.discord_url,
    layout.value.questmaster_url ? `${layout.value.questmaster_url}/` : null,
  ].filter(Boolean),
}));
</script>

<template>
  <SiteFrame>
    <NuxtPage />
  </SiteFrame>
</template>
