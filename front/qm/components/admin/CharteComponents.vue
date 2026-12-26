<script setup lang="ts">
/**
 * The charte's « Composants » section (`/admin/charte/#composants`): which
 * control draws which kind of choice, with live samples. The rules are
 * enforced by `ViewSwitch.test.ts` (no daisyUI tabs, no hand-made switch).
 */
import { ref } from "vue";

import ViewSwitch from "@shared/components/ViewSwitch.vue";

const VIEWS = [
  { key: "month", label: "Mois" },
  { key: "year", label: "Année" },
  { key: "all", label: "Depuis le début" },
];
const ICONED = [
  { key: "faq", label: "FAQ", icon: "ph-users-three" },
  { key: "mj", label: "Guide des MJ", icon: "ph-crown" },
];
const view = ref("all");
const compactView = ref("all");
const iconed = ref("faq");

const FILTERS = [
  { key: "open", label: "Ouvertes" },
  { key: "mine", label: "Je mène" },
];
const filters = ref(new Set(["open"]));
function toggle(key: string): void {
  const next = new Set(filters.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  filters.value = next;
}

const RULES = [
  {
    kind: "Un choix parmi quelques vues",
    use: "Sélecteur de vue (ViewSwitch) : la vue choisie remplie en couleur primaire.",
    where: "Période des statistiques, règlements, guides de l'aide, classement, remerciements reçus ou envoyés.",
  },
  {
    kind: "Plusieurs filtres indépendants",
    use: "Boutons bascule (aria-pressed) : primaire avec une coche quand actif, contour sinon.",
    where: "Filtres rapides de la recherche des annonces.",
  },
  {
    kind: "Une action",
    use: "Un bouton simple, jamais un état sélectionné.",
    where: "Zoom du graphe, pagination.",
  },
  {
    kind: "Un champ de formulaire",
    use: "Boutons radio natifs dans un fieldset ; leurs couleurs propres si elles portent un sens (type de partie).",
    where: "Formulaire d'annonce.",
  },
];
</script>

<template>
  <section id="composants" class="mb-10" aria-labelledby="composants-title">
    <h2 id="composants-title" class="text-xl font-bold mb-1">Composants</h2>
    <p class="text-sm text-base-content/70 mb-4">
      Un même besoin, un même dessin. Un test refuse les onglets daisyUI (<code>tabs</code>) et les groupes
      <code>join</code> faits main avec un état sélectionné.
    </p>

    <h3 class="font-bold mb-2">Quel contrôle pour quel choix</h3>
    <div class="overflow-x-auto mb-6">
      <table class="table table-sm">
        <caption class="sr-only">Le contrôle à utiliser pour chaque sorte de choix</caption>
        <thead>
          <tr>
            <th scope="col">Besoin</th>
            <th scope="col">Contrôle</th>
            <th scope="col">Exemples</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="rule in RULES" :key="rule.kind">
            <th scope="row" class="font-semibold">{{ rule.kind }}</th>
            <td>{{ rule.use }}</td>
            <td class="text-base-content/70">{{ rule.where }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <h3 class="font-bold mb-2">Sélecteur de vue</h3>
    <div class="flex flex-wrap items-center gap-x-8 gap-y-4 mb-3">
      <figure class="space-y-1">
        <ViewSwitch v-model="view" label="Exemple : période" :items="VIEWS" />
        <figcaption class="text-xs text-base-content/70">Taille normale, 32 px</figcaption>
      </figure>
      <figure class="space-y-1">
        <ViewSwitch v-model="iconed" label="Exemple : guides" :items="ICONED" />
        <figcaption class="text-xs text-base-content/70">Avec icônes</figcaption>
      </figure>
      <figure class="space-y-1">
        <ViewSwitch v-model="compactView" label="Exemple : période compacte" :items="VIEWS" compact />
        <figcaption class="text-xs text-base-content/70">Compacte, 24 px : en-tête de carte dense</figcaption>
      </figure>
    </div>
    <ul class="list-disc ps-5 text-sm space-y-1 mb-6">
      <li>
        L'état choisi se voit autrement que par une ombre ou une teinte : au moins 3:1 face aux autres choix (WCAG
        1.4.11). Le remplissage primaire donne 10:1 en clair et 8,4:1 en sombre ; l'onglet daisyUI ne donnait que
        1,1:1.
      </li>
      <li>Les choix non retenus en <code>base-content/80</code>, jamais la teinte à 50 % de daisyUI (3,8:1).</li>
      <li>Cibles de 32 px, 24 px au minimum (WCAG 2.5.8) et seulement en compact.</li>
      <li>
        Placé juste sous le titre qu'il change, aligné comme lui : centré sous un titre centré (pages publiques,
        panneau du tableau de bord), à gauche sous un titre à gauche (pages d'administration, cartes). Jamais sur la
        ligne du titre ni poussé à droite.
      </li>
      <li>
        Choix dans l'URL (partageable, bouton retour) : des liens et <code>aria-current="page"</code>. Choix local : des
        boutons radio, que les flèches parcourent. Le composant choisit selon que ses éléments ont un <code>to</code>.
      </li>
      <li>Jamais <code>role="tablist"</code> : aucune de ces pages n'échange des panneaux sur place.</li>
    </ul>

    <h3 class="font-bold mb-2">Filtres indépendants</h3>
    <fieldset class="flex flex-wrap gap-2 mb-2 min-w-0" aria-label="Exemple : filtres">
      <button
        v-for="filter in FILTERS"
        :key="filter.key"
        type="button"
        class="btn btn-xs"
        :class="filters.has(filter.key) ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="filters.has(filter.key)"
        @click="toggle(filter.key)"
      >
        <i v-if="filters.has(filter.key)" class="ph ph-check" aria-hidden="true"></i>
        {{ filter.label }}
      </button>
    </fieldset>
    <p class="text-sm text-base-content/70">
      Plusieurs peuvent être actifs à la fois : <code>aria-pressed</code>, et une coche en plus de la couleur.
    </p>
  </section>
</template>
