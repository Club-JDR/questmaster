<script setup lang="ts">
/**
 * The error pages as visitors see them, without causing the error: each kind
 * (`?type=`), as a page or under a page's title (`?niveau=section`). Their
 * buttons stay harmless: "Réessayer" does nothing, "Recharger" reloads this page.
 * From the charte (`/admin/charte/`).
 */
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

import ErrorState from "@shared/components/ErrorState.vue";
import ViewSwitch from "@shared/components/ViewSwitch.vue";
import { MISSING_RESOURCE, TRY_AGAIN, type ErrorKind } from "@shared/errorStates";

interface Sample {
  id: string;
  label: string;
  kind: ErrorKind;
  title?: string;
  message?: string;
}

const SAMPLES: Sample[] = [
  { id: "adresse", label: "Adresse inconnue", kind: "not-found" },
  { id: "introuvable", label: "Annonce introuvable", kind: "not-found", title: "Annonce introuvable", message: MISSING_RESOURCE },
  { id: "refus", label: "Accès refusé", kind: "forbidden" },
  { id: "echec", label: "Échec de chargement", kind: "failed", message: `Impossible de charger cette annonce. ${TRY_AGAIN}` },
  { id: "version", label: "Nouvelle version", kind: "stale" },
  { id: "hors-ligne", label: "Hors ligne", kind: "offline" },
];

const route = useRoute();
const sample = computed(() => SAMPLES.find((each) => each.id === route.query.type) ?? SAMPLES[0]!);
const level = computed(() => (route.query.niveau === "section" ? "section" : "page"));
const sampleLinks = computed(() =>
  SAMPLES.map((each) => ({ key: each.id, label: each.label, to: { query: { ...route.query, type: each.id } } })),
);
const levelLinks = computed(() =>
  [
    { key: "page", label: "Pleine page" },
    { key: "section", label: "Sous le titre d'une page" },
  ].map((each) => ({ ...each, to: { query: { ...route.query, niveau: each.key } } })),
);

function noop(): void {}
</script>

<template>
  <div class="card glass-nav bg-base-100 p-3 flex flex-col items-start gap-3">
    <p class="text-sm text-base-content/70">
      Aperçu des pages d'erreur, sans erreur réelle.
      <RouterLink to="/admin/charte/" class="link">Revenir à la charte</RouterLink>
    </p>
    <ViewSwitch :model-value="sample.id" label="Aperçu des pages d'erreur" :items="sampleLinks" />
    <ViewSwitch :model-value="level" label="Affichage de l'erreur" :items="levelLinks" />
  </div>

  <!-- A page's own title above the error, as on the admin and list pages. -->
  <h1 v-if="level === 'section'" class="text-2xl font-black mt-6">Systèmes</h1>
  <ErrorState
    :kind="sample.kind"
    :title="sample.title"
    :message="sample.message"
    :level="level"
    :retry="noop"
    :reload-href="route.fullPath"
  />
</template>
