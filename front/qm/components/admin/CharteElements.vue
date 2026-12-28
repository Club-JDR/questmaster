<script setup lang="ts">
/**
 * The charte's « Éléments partagés » section (`/admin/charte/#elements`): the
 * shapes every page shares (the ×, a dialog's foot, an empty list, an avatar,
 * a banner and an error, a badge, a card, a field), with live samples. The
 * rules are enforced by `buttonIcons.test.ts` (one ×) and `designRules.test.ts`
 * (the others).
 */
import { ref, useId } from "vue";

import CloseButton from "@shared/components/CloseButton.vue";
import DetailsToggle from "@shared/components/DetailsToggle.vue";
import EmptyState from "@shared/components/EmptyState.vue";
import UserAvatar from "@shared/components/UserAvatar.vue";
import { HINT, LABEL } from "@shared/forms";

import { OPEN, OUTCOMES } from "../../admin/decisions";
import { STATUS_BADGES, STATUSES } from "../../admin/projects";
import { TODO_DONE } from "../../admin/todos";

const id = useId();
const unfolded = ref(false);
const ADA = { name: "Ada", avatar: null };

/** Every status badge of the admin pages, with its colour: the table the pages follow. */
const STATUS_TABLE = [
  {
    what: "Projet",
    badges: (Object.keys(STATUSES) as (keyof typeof STATUSES)[]).map((key) => ({ label: STATUSES[key], badge: STATUS_BADGES[key] })),
  },
  { what: "Décision", badges: [OPEN, ...Object.values(OUTCOMES)] },
  {
    what: "Tâche",
    badges: [TODO_DONE],
  },
  {
    what: "Formule d'adhésion",
    badges: [
      { label: "Active", badge: "badge-success" },
      { label: "Inactive", badge: "badge-ghost" },
    ],
  },
];
</script>

<template>
  <section id="elements" class="mb-10" aria-labelledby="elements-title">
    <h2 id="elements-title" class="text-xl font-bold mb-1">Éléments partagés</h2>
    <p class="text-sm text-base-content/70 mb-4">
      Les formes que toutes les pages partagent. Chacune a son composant ou sa constante : on s'en sert, on ne la
      redessine pas. Des tests le vérifient dans tout le code (<code>buttonIcons.test.ts</code>,
      <code>designRules.test.ts</code>).
    </p>

    <h3 class="font-bold mb-2">Fermer, retirer</h3>
    <div class="flex flex-wrap items-end gap-x-8 gap-y-4 mb-3">
      <figure class="space-y-1">
        <CloseButton label="Exemple : fermer" />
        <figcaption class="text-xs text-base-content/70">32 px : un message, une visite, un panneau</figcaption>
      </figure>
      <figure class="space-y-1">
        <span class="badge badge-outline gap-1 pe-0.5">D&amp;D 5 <CloseButton compact label="Exemple : retirer D&D 5" /></span>
        <figcaption class="text-xs text-base-content/70">Compact, 24 px : un filtre, une ligne de liste</figcaption>
      </figure>
    </div>
    <p class="text-sm mb-6">
      Toujours <code>CloseButton</code> : un × carré, fantôme, nommé (« Fermer », ou « Retirer … » qui dit quoi).
      Jamais un × rond ou fait main.
    </p>

    <h3 class="font-bold mb-2">Pied d'un dialogue</h3>
    <div class="flex flex-wrap items-end gap-x-8 gap-y-4 mb-3">
      <figure class="space-y-1">
        <div class="flex gap-2">
          <button type="button" class="btn btn-ghost">Annuler</button>
          <button type="button" class="btn btn-primary">Enregistrer</button>
        </div>
        <figcaption class="text-xs text-base-content/70">L'action, en primaire, à droite</figcaption>
      </figure>
      <figure class="space-y-1">
        <div class="flex gap-2">
          <button type="button" class="btn btn-ghost">Annuler</button>
          <button type="button" class="btn btn-error">Supprimer</button>
        </div>
        <figcaption class="text-xs text-base-content/70">Une action destructrice : en rouge, texte Nuit</figcaption>
      </figure>
    </div>
    <p class="text-sm mb-6">
      Le retour (« Annuler », « Fermer », « Garder », « Rester sur la page », « Passer ») est toujours un bouton fantôme, dans un dialogue comme dans un panneau : il ne concurrence
      pas l'action. Une seule action pleine par dialogue.
    </p>

    <h3 class="font-bold mb-2">Libellé d'un bouton</h3>
    <div class="flex flex-wrap gap-2 mb-3">
      <button type="button" class="btn btn-sm btn-ghost">Commenter</button>
      <button type="button" class="btn btn-sm btn-ghost">Terminer</button>
      <button type="button" class="btn btn-sm btn-primary">Prendre</button>
      <button type="button" class="btn btn-sm btn-ghost">
        <i class="ph ph-arrow-left" aria-hidden="true"></i> Revenir aux projets
      </button>
    </div>
    <p class="text-sm mb-6">
      Un bouton ou un lien d'action dit ce qu'il fait, à l'infinitif : « Terminer », pas « Terminé » ni « Je
      prends » ; « Revenir aux projets », pas « Retour aux projets » ni « Projets ». Un état se dit dans un badge,
      jamais dans un bouton. Gardent leur nom : ce qui mène à une page ou une rubrique (« Aide », « Statistiques »,
      « Modèles »), ce qu'on déplie (« Détails et journal »), une création (« Nouveau projet »), les pas d'une suite
      (« Précédent », « Suivant »), une réponse (« Oui », « Non merci ») et l'acceptation du règlement
      (« J'accepte le règlement »).
    </p>

    <h3 class="font-bold mb-2">États vides</h3>
    <div class="grid gap-4 sm:grid-cols-2 mb-3">
      <figure class="card bg-base-100 border border-base-300 p-2">
        <EmptyState
          icon="ph-magnifying-glass"
          text="Aucune annonce ne correspond à cette recherche."
          hint="Retirez un filtre pour en voir plus."
        />
        <figcaption class="text-xs text-base-content/70 text-center">Une page ou une liste entière</figcaption>
      </figure>
      <figure class="card bg-base-100 border border-base-300 p-4 space-y-1">
        <h4 class="text-sm font-bold">Sous-tâches</h4>
        <EmptyState section text="Aucune sous-tâche." />
        <figcaption class="text-xs text-base-content/70 pt-2">Une section d'une carte</figcaption>
      </figure>
    </div>
    <p class="text-sm mb-6">
      Toujours <code>EmptyState</code> : une phrase finie, avec un point ; pour une page ou une liste, son icône et une
      piste pour en sortir ; dans une cellule de tableau, la phrase seule. Jamais un bandeau d'information ni d'avertissement : rien n'est en faute.
    </p>

    <h3 class="font-bold mb-2">Avatars</h3>
    <div class="flex flex-wrap items-end gap-x-8 gap-y-4 mb-3">
      <figure class="space-y-1">
        <div class="flex items-center gap-3">
          <UserAvatar :user="ADA" size="sm" />
          <UserAvatar :user="ADA" size="md" />
          <UserAvatar :user="ADA" size="lg" />
        </div>
        <figcaption class="text-xs text-base-content/70">24, 32 et 40 px ; sans photo, une silhouette</figcaption>
      </figure>
      <figure class="space-y-1">
        <div class="flex items-center gap-4">
          <UserAvatar :user="ADA" size="lg" ring="primary" />
          <UserAvatar :user="ADA" ring="secondary" />
        </div>
        <figcaption class="text-xs text-base-content/70">Anneau : joueur·euse, spectateur·ice</figcaption>
      </figure>
      <figure class="space-y-1">
        <div class="flex items-center gap-4">
          <UserAvatar :user="null" />
          <UserAvatar :user="null" size="lg" ring="primary" />
        </div>
        <figcaption class="text-xs text-base-content/70">Personne : tâche à prendre ; place libre (anneau)</figcaption>
      </figure>
    </div>
    <p class="text-sm mb-6">
      Toujours <code>UserAvatar</code> : <code>sm</code> pour une ligne, <code>md</code> pour une carte ou un toast,
      <code>lg</code> pour une liste de personnes. Jamais d'initiales (un pseudo en donne d'étranges). Seuls l'en-tête du
      profil, le graphe du réseau et les bandeaux d'image des annonces dessinent les leurs.
    </p>

    <h3 class="font-bold mb-2">Bandeaux et erreurs</h3>
    <div class="grid gap-4 sm:grid-cols-2 mb-3">
      <figure class="space-y-2">
        <div class="alert alert-info text-sm">
          <i class="ph ph-info" aria-hidden="true"></i><span>Les inscriptions ouvrent lundi.</span>
        </div>
        <div class="alert alert-warning text-sm">
          <i class="ph ph-warning" aria-hidden="true"></i><span>Le forum des projets n'est pas réglé.</span>
        </div>
        <figcaption class="text-xs text-base-content/70">Bandeau de page : 14 px, son icône en tête</figcaption>
      </figure>
      <figure class="space-y-1">
        <label :for="`${id}-title`" :class="LABEL">Titre</label>
        <input
          :id="`${id}-title`"
          class="input input-bordered input-error w-full"
          aria-invalid="true"
          :aria-describedby="`${id}-title-error`"
        />
        <p :id="`${id}-title-error`" class="text-sm text-error-accent mt-1">Le titre est obligatoire.</p>
        <figcaption class="text-xs text-base-content/70 pt-1">Erreur de champ : bord rouge, une ligne reliée</figcaption>
      </figure>
    </div>
    <ul class="list-disc ps-5 text-sm space-y-1 mb-6">
      <li>
        Un bandeau (<code>alert text-sm</code>, son icône d'abord, <code>mb-4</code> sous lui) dit l'état d'une page et la
        piste pour en sortir.
      </li>
      <li>
        Dans un formulaire, une erreur est une ligne <code>text-sm text-error-accent</code> (<code>role="alert"</code>) :
        sous son champ, reliée par <code>aria-describedby</code>, ou au-dessus des boutons pour un refus de l'API. Jamais
        un bandeau rouge ; seul un avertissement permanent (<code>role="note"</code>) en est un.
      </li>
    </ul>

    <h3 class="font-bold mb-2">Badges</h3>
    <div class="overflow-x-auto mb-3">
      <table class="table table-sm">
        <caption class="sr-only">Les badges de statut et leurs couleurs</caption>
        <thead>
          <tr>
            <th scope="col">Statut de</th>
            <th scope="col">Badges</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in STATUS_TABLE" :key="row.what">
            <th scope="row" class="font-semibold">{{ row.what }}</th>
            <td>
              <span class="flex flex-wrap gap-1">
                <span v-for="badge in row.badges" :key="badge.label" class="badge badge-sm" :class="badge.badge">{{
                  badge.label
                }}</span>
              </span>
            </td>
          </tr>
          <tr>
            <th scope="row" class="font-semibold">Type, étiquette</th>
            <td>
              <span class="flex flex-wrap gap-1">
                <span class="badge badge-sm badge-outline">Événement</span>
                <span class="badge badge-sm badge-outline">D&amp;D 5</span>
              </span>
            </td>
          </tr>
          <tr>
            <th scope="row" class="font-semibold">Sens fixe du club</th>
            <td>
              <span class="flex flex-wrap gap-1">
                <span class="badge badge-sm color-oneshot">One-shot</span>
                <span class="badge badge-sm color-campaign">Campagne</span>
                <span class="badge badge-sm color-18plus">18+</span>
              </span>
            </td>
          </tr>
          <tr>
            <th scope="row" class="font-semibold">Compteur</th>
            <td>
              <span class="flex flex-wrap items-center gap-1">
                <span class="badge badge-sm badge-primary">2<span class="sr-only"> à traiter</span></span>
                <span class="badge badge-xs badge-primary">1<span class="sr-only"> filtre appliqué</span></span>
                <span class="badge badge-sm badge-secondary">3</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="text-sm mb-6">
      La forme dit la nature : un statut est coloré, un type ou une étiquette en contour, un sens fixe du club garde sa
      couleur. Un compteur de ce qui attend (« 2 à traiter ») ou des filtres appliqués est en
      <code>badge-primary</code> (violet en clair, Or en sombre ; <code>badge-xs</code> dans un bouton de filtre) ; une simple quantité (onglet,
      liste) est en <code>badge-secondary</code> (Or en clair, Lavande en sombre). Sinon toujours <code>badge-sm</code>, texte Nuit sur les couleurs ; le
      statut garde son mot, la couleur n'est jamais seule.
    </p>

    <h3 class="font-bold mb-2">Carte d'un élément</h3>
    <figure class="mb-3 max-w-xl">
      <article class="card bg-base-100 border border-base-300" :aria-labelledby="`${id}-card`">
        <div class="card-body p-4 gap-3">
          <div class="flex items-start gap-2">
            <div class="flex-1 min-w-0 space-y-1">
              <div class="flex items-center gap-2 flex-wrap">
                <h4 :id="`${id}-card`" class="font-bold text-lg">Réserver la salle</h4>
              </div>
              <p class="flex flex-wrap items-center gap-x-2 text-sm text-base-content/70">
                <span class="flex items-center gap-1.5 text-base-content"><UserAvatar :user="ADA" size="sm" />Ada</span>
                · Créée à la main · pour le 7 janv.
              </p>
            </div>
            <button type="button" class="btn btn-sm btn-ghost btn-square" title="Modifier">
              <i class="ph ph-pencil-simple" aria-hidden="true"></i><span class="sr-only">Exemple : modifier</span>
            </button>
            <button type="button" class="btn btn-sm btn-ghost btn-square" title="Autres actions">
              <i class="ph ph-dots-three-outline" aria-hidden="true"></i><span class="sr-only">Exemple : autres actions</span>
            </button>
          </div>
          <div class="flex items-center justify-between">
            <h5 class="text-sm font-bold">Sous-tâches</h5>
            <button type="button" class="btn btn-sm btn-ghost btn-square" title="Nouvelle sous-tâche">
              <i class="ph ph-plus" aria-hidden="true"></i><span class="sr-only">Exemple : nouvelle sous-tâche</span>
            </button>
          </div>
          <EmptyState section text="Aucune sous-tâche." />
          <div class="flex flex-wrap items-center gap-2 border-t border-base-300 pt-3">
            <DetailsToggle v-model="unfolded" :controls="`${id}-details`" :count="2" />
            <span class="ml-auto flex gap-2">
              <button type="button" class="btn btn-sm btn-ghost">Commenter</button>
              <button type="button" class="btn btn-sm btn-primary">Terminer</button>
            </span>
          </div>
          <p v-if="unfolded" :id="`${id}-details`" class="text-sm text-base-content/70">
            Le journal de la tâche : qui l'a prise, commentée, terminée.
          </p>
        </div>
      </article>
    </figure>
    <ol class="list-decimal ps-5 text-sm space-y-1 mb-6">
      <li>
        En-tête : le titre et ses badges (seulement ce que la carte ne dit pas déjà : qui a pris une tâche se voit à
        son avatar), puis les actions fréquentes en icônes ; les rares dans « ⋯ ».
      </li>
      <li>
        Sous le titre, une ligne de contexte en <code>text-sm text-base-content/70</code> : d'abord la personne
        (avatar et nom, « Personne » sinon), puis l'origine et les dates.
      </li>
      <li>Sections : un titre <code>text-sm font-bold</code>, son « + » au bout de la ligne.</li>
      <li>
        Pied : <code>DetailsToggle</code> à gauche (« Détails et journal », son nombre d'entrées), l'action principale
        seule pleine, à droite.
      </li>
    </ol>

    <h3 class="font-bold mb-2">Champs de formulaire</h3>
    <figure class="space-y-1 max-w-sm mb-3">
      <label :for="`${id}-due`" :class="LABEL">Échéance (facultatif)</label>
      <input :id="`${id}-due`" type="date" class="input input-bordered w-full" :aria-describedby="`${id}-due-hint`" />
      <p :id="`${id}-due-hint`" :class="HINT">Le bot la rappelle dans le post deux jours avant.</p>
    </figure>
    <p class="text-sm">
      Les constantes <code>LABEL</code> et <code>HINT</code> de <code>@shared/forms</code>, partout : libellé 14 px gras
      dans la couleur du texte, aide 14 px à /70, 4 px sous son champ et reliée par <code>aria-describedby</code>.
      « (facultatif) » plutôt qu'une étoile sur les champs obligatoires.
    </p>
  </section>
</template>
