<script setup lang="ts">
/**
 * The game lists' search: one field for the name and the filters (status,
 * type, public, system, VTT), with quick queries, among them the club's most
 * played system and most used VTT. Searching emits the filters; the page puts
 * them in the URL, which drives the list.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import SmartSearch, { type QuickQuery } from "@shared/components/SmartSearch.vue";
import { quote, type ParsedQuery } from "@shared/search/query";

import { filtersToSearch, gameSearchSchema, searchToFilters, type GameFilters, type GameListKind } from "../../games";

const props = defineProps<{
  kind: GameListKind;
  filters: GameFilters;
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** GMs and admins may list drafts. */
  showDrafts: boolean;
  /** The most played system and most used VTT of the last 12 months, if known. */
  topSystem?: string | null;
  topVtt?: string | null;
  /** GMs' names, most active first (the `mj:` suggestions). */
  gms?: string[];
}>();
const emit = defineEmits<{ search: [filters: GameFilters] }>();

const schema = computed(() =>
  gameSearchSchema({ systems: props.systems, vtts: props.vtts, gms: props.gms ?? [] }, props.showDrafts),
);
const query = computed(() => filtersToSearch(props.filters, props.kind, schema.value));

const quick = computed<QuickQuery[]>(() => {
  const known = (items: { name: string }[], name?: string | null) => (name && items.some((i) => i.name === name) ? name : null);
  const system = known(props.systems, props.topSystem);
  const vtt = known(props.vtts, props.topVtt);
  return [
    { label: "Campagnes", query: "type:campagne" },
    { label: "One-shots", query: "type:one-shot" },
    { label: "Tout public", query: "public:tout-public" },
    ...(system
      ? [
          {
            label: `Le plus joué : ${system}`,
            query: `système:${quote(system)}`,
            title: "Le système le plus joué ces 12 derniers mois",
          },
        ]
      : []),
    ...(vtt
      ? [{ label: `VTT n°1 : ${vtt}`, query: `vtt:${quote(vtt)}`, title: "Le VTT le plus utilisé ces 12 derniers mois" }]
      : []),
    { label: "Le week-end", query: "jour:samedi,dimanche" },
    { label: "En soirée", query: "après:19h" },
    { label: "Hebdomadaires", query: "fréquence:hebdomadaire" },
    ...(props.kind === "all" ? [{ label: "Complètes", query: "statut:complète" }] : []),
    ...(props.showDrafts ? [{ label: "Brouillons", query: "statut:brouillon" }] : []),
  ];
});

function search(parsed: ParsedQuery): void {
  emit("search", searchToFilters(parsed, props.kind));
}
</script>

<template>
  <SmartSearch
    input-id="game-search"
    label="Rechercher des annonces"
    placeholder="Nom de l'annonce, ou un filtre : statut:, type:, système:…"
    :schema="schema"
    :query="query"
    :quick="quick"
    @search="search"
  />
</template>
