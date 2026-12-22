---
title: Comment suivre un projet des admins ?
summary: Chaque projet a son post dans le forum des projets, ses étiquettes de type et de statut tenues par le bot. `/projet` sur Discord ou **Projets** (`/admin/projets/`) en crée un ; la page le confie, partage ses infos (gardées dans son journal), le met en attente, lui donne des jalons, demande l'avis des admins, lui crée des tâches dans la todo, le termine ou l'abandonne. **Statistiques** donne ses chiffres par année et par type. Le bot y envoie les rappels.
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
**Créer un projet :** `/projet` sur Discord, ou **Nouveau projet** sur la page. Le bot ouvre un post dans le forum des projets, avec le premier message et un lien vers la page. Un post déjà ouvert se fait suivre : lancez `/projet` dans ce post, ou collez son lien dans « Post existant du forum ».

**Les étiquettes** du post disent son type et son statut (Idée, En cours, En attente, Terminé, Abandonné) ; le bot les change quand le projet change. Les types se gèrent avec **Types** : chacun est une étiquette du forum, renommée avec lui. Un type qu'un projet porte ne se supprime pas.

**Qui le porte :** un·e admin que QuestMaster a vu·e avec le rôle admin. **Ça m'intéresse** vous ajoute à ses intéressé·es ; **Les miens** liste les projets que vous portez ou suivez.

**Informer** : une avancée, une nouvelle ? **Informer** la poste dans le post, à votre nom, sans mentionner personne, et l'ajoute au **journal** du projet (**Détails et journal**, en bas de la carte). Le journal garde, daté et signé, l'essentiel d'une discussion qui peut devenir longue : les infos et tout ce qui a été fait (statut, jalons, demandes d'avis…). Pour savoir où en est un projet, lisez son journal plutôt que tout le post.

**Mettre en attente** : le projet attend une réponse, un budget… ? Dites quoi ; le bot l'écrit dans le post, l'étiquette passe à **En attente**, et la carte le montre. **En attente** les liste. **Reprendre** le remet en cours, avec un mot facultatif que le bot écrit aussi.

**Les jalons** : les étapes du projet, chacune avec sa date et, si besoin, sa propre personne en charge. Cochez-les sur la page quand ils sont faits ; un jalon dépassé y est signalé. **L'échéance** donnée à la création devient le jalon « Échéance » : changez-la en modifiant ce jalon. La carte montre comme échéance la date du dernier jalon.

**L'avis des admins** : **Demander un avis…** poste dans le post du projet une consultation ou une validation, auxquelles chaque admin répond D'accord, Suggestion, Objection ou Sans avis. Voir « Comment demander l'avis des admins sur un projet ? ».

**Les tâches liées** : « Nouvelle tâche » dans la carte du projet crée une tâche de la todo, postée dans le salon des admins avec un lien **Voir le projet**. La carte liste ces tâches et leur état.

**Les statistiques** (**Statistiques**, `/admin/projets/statistiques/`) : pour une année, les projets ouverts, terminés et abandonnés, la durée médiane des projets terminés et les jalons tenus à leur date, en tout et par type. Un jalon est tenu s'il est coché au plus tard à sa date. Aucun classement des admins.

**Les rappels** arrivent dans le post du projet, une fois par jour à l'heure réglée dans **Paramètres › Projets des admins** (10 h par défaut). Ils mentionnent la personne en charge du jalon, sinon du projet, sinon les intéressé·es, sinon le rôle des admins :

- un jalon, deux jours avant sa date, puis une fois le lendemain s'il est dépassé et pas coché ; changer sa date le fait rappeler de nouveau ;
- une demande d'avis, la veille de sa date, en mentionnant seulement les admins qui n'ont pas répondu ;
- un projet **en sommeil** : personne n'a écrit dans son post depuis sa période (21 jours par défaut, réglée par projet). Le bot demande s'il continue, passe en attente ou est abandonné, puis plus rien avant une autre période. Les messages du bot ne comptent pas.

Un projet **En attente** n'a aucun rappel.

**Terminer ou abandonner :** le bot l'écrit dans le post, avec le bilan ou la raison (obligatoire pour un abandon), puis archive le post sans le verrouiller. Terminer coche les jalons restants. Un message dans le post le rouvre sur Discord, pas le projet : **Rouvrir** le remet en cours.

**Le forum** se règle dans **Paramètres › ID du forum des projets** ; sans lui, aucun projet ne se crée. Le bot doit pouvoir gérer les salons et les fils de ce forum.

**La visite guidée** : le bouton **Visite guidée**, en haut de **Projets**, fait le tour de la page et d'une carte de projet.
