---
title: Comment suivre un projet des admins ?
summary: Chaque projet a son post dans le forum des projets, ses étiquettes de type et de statut tenues par le bot. `/projet` sur Discord ou **Projets** (`/admin/projets/`) en crée un ; la page le confie, partage ses infos (gardées dans son journal), le met en attente, lui crée ses tâches dans la todo (datées ou non, sur sa frise des échéances), demande l'avis des admins, le termine ou l'abandonne. **Statistiques** donne ses chiffres par année et par type. Le bot y envoie les rappels.
category: Tâches des admins
audience: admin
link: /admin/projets/
order: 30
wordings:
  - projet
  - forum des projets
  - porter un projet
  - abandonner un projet
  - jalon
  - frise des échéances
  - tâche liée à un projet
  - statistiques des projets
  - rappel des projets
  - informer
  - journal d'un projet
  - mettre en attente
  - en attente
  - reprendre un projet
  - échéance d'un projet
related:
  - admin-projets-avis
  - admin-todo
  - admin-decisions
  - admin-parametres
---
**Créer un projet :** `/projet` sur Discord, ou **Nouveau projet** sur la page. Le bot ouvre un post dans le forum des projets, avec le premier message et un lien vers la page. Un post déjà ouvert se fait suivre : `/projet` dans ce post, ou son lien dans « Post existant du forum ».

**Les étiquettes** du post disent son type et son statut (En cours dès sa création, En attente, Terminé, Abandonné) ; le bot les change quand le projet change. **Types** les gère : chacun est une étiquette du forum ; un type utilisé ne se supprime pas.

**Qui le porte :** un·e admin que QuestMaster a vu·e avec le rôle admin. **Suivre** (l'étoile de la carte) vous ajoute à ses intéressé·es ; **Les miens** liste les projets que vous portez ou suivez.

**Informer** : une avancée, une nouvelle ? **Informer** la poste dans le post, à votre nom, sans mentionner personne, et l'ajoute au **journal** du projet (**Détails et journal**, en bas de la carte). Le journal garde, daté et signé, tout ce qui a été fait (infos, statut, tâches, avis…).

**Mettre en attente** (menu **⋯** de la carte) : le projet attend une réponse, un budget… ? Dites quoi ; le bot l'écrit dans le post et l'étiquette passe à **En attente** (la liste du même nom). **Reprendre** le remet en cours, avec un mot facultatif que le bot écrit aussi.

**L'avis des admins** : **Demander un avis…** (le **+** de la section) poste dans le post du projet une consultation ou une validation, (réponses : D'accord, Suggestion, Objection, Sans avis). Voir « Comment demander l'avis des admins sur un projet ? ».

**Les tâches** : les étapes du projet sont des tâches de la todo. Le **+** de la section en crée une, datée ou non, avec un lien **Voir le projet** ; postée dans #admin-todo si la case est cochée. Le bot écrit dans le post sa création et sa fin. La carte liste celles à faire (l'avatar de qui l'a prise, en rouge si en retard). Une tâche datée après l'échéance du projet décale l'échéance, sur votre accord ; une échéance avant une tâche ouverte est refusée.

**La frise des échéances**, sous la carte : les tâches datées à leur date, les autres au jour où elles ont été faites, aujourd'hui et l'**échéance** du projet (réglée avec **Modifier**).

**Les statistiques** (**Statistiques**, `/admin/projets/statistiques/`) : pour une année, les projets ouverts, terminés et abandonnés, la durée médiane des projets terminés, les tâches datées faites à temps (au plus tard à leur date) et les échéances tenues (projet terminé au plus tard ce jour-là, hors abandons), en tout et par type. Aucun classement des admins.

**Les rappels** arrivent dans le post du projet, une fois par jour à l'heure réglée dans **Paramètres › Projets des admins** (10 h par défaut). Ils mentionnent qui le porte, sinon les intéressé·es, sinon les admins :

- l'échéance, deux jours avant, puis une fois le lendemain si elle passe ; la changer la fait rappeler de nouveau ;
- une demande d'avis, la veille de sa date, en mentionnant seulement les admins qui n'ont pas répondu ;
- un projet **en sommeil** : personne n'a écrit dans son post depuis sa période (21 jours par défaut, réglée par projet). Le bot demande s'il continue, puis plus rien avant une autre période. Les messages du bot ne comptent pas.

Une tâche postée est rappelée dans #admin-todo, les autres dans le post ; son retard s'écrit au journal. Un projet **En attente** n'a aucun rappel, ses tâches non plus.

**Terminer ou abandonner** (menu **⋯**) : le bot l'écrit dans le post, avec le bilan ou la raison (obligatoire pour un abandon), puis archive le post sans le verrouiller. Terminer peut terminer aussi ses tâches encore ouvertes (case cochée par défaut) ; sinon elles restent dans la todo. Un message rouvre le post, pas le projet : **Rouvrir** le remet en cours.

**Le forum** se règle dans **Paramètres › ID du forum des projets** (sans lui, pas de projet) ; le bot doit pouvoir y gérer salons et fils.

**La visite guidée** (en haut de **Projets**) fait le tour de la page et d'une carte.
