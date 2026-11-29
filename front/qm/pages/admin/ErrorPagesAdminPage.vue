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

function noop(): void {}
</script>

<template>
  <nav aria-label="Aperçu des pages d'erreur" class="card glass-nav bg-base-100 p-3 flex flex-col gap-3">
    <p class="text-sm text-base-content/70">
      Aperçu des pages d'erreur, sans erreur réelle.
      <RouterLink to="/admin/charte/" class="link">Retour à la charte</RouterLink>
    </p>
    <ul class="flex flex-wrap gap-2">
      <li v-for="each in SAMPLES" :key="each.id">
        <RouterLink
          :to="{ query: { ...route.query, type: each.id } }"
          class="btn btn-sm"
          :class="each.id === sample.id ? 'btn-primary' : 'btn-ghost'"
          :aria-current="each.id === sample.id ? 'page' : undefined"
        >
          {{ each.label }}
        </RouterLink>
      </li>
    </ul>
    <ul class="flex flex-wrap gap-2">
      <li v-for="[id, label] in [['page', 'Pleine page'], ['section', 'Sous le titre d\'une page']]" :key="id">
        <RouterLink
          :to="{ query: { ...route.query, niveau: id } }"
          class="btn btn-sm"
          :class="id === level ? 'btn-primary' : 'btn-ghost'"
          :aria-current="id === level ? 'page' : undefined"
        >
          {{ label }}
        </RouterLink>
      </li>
    </ul>
  </nav>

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
