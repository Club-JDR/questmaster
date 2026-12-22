---
title: Comment suivre un projet des admins ?
summary: Chaque projet a son post dans le forum des projets, ses étiquettes de type et de statut tenues par le bot. `/projet` sur Discord ou **Projets** (`/admin/projets/`) en crée un ; la page le suit, le confie, lui donne des jalons, demande sa validation aux admins, lui crée des tâches dans la todo, le termine ou l'abandonne. **Statistiques** donne ses chiffres par année et par type. Le bot y envoie les rappels.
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
  - validation d'un projet
  - tâche liée à un projet
  - statistiques des projets
  - à valider
  - rappel des projets
related:
  - admin-todo
  - admin-decisions
  - admin-parametres
---
**Créer un projet :** `/projet` sur Discord, ou **Nouveau projet** sur la page. Le bot ouvre un post dans le forum des projets, avec le premier message et un lien vers la page. Un post déjà ouvert se fait suivre : lancez `/projet` dans ce post, ou collez son lien dans « Post existant du forum ».

**Les étiquettes** du post disent son type et son statut (Idée, En cours, En pause, Terminé, Abandonné) ; le bot les change quand le projet change. Les types se gèrent avec **Types** : chacun est une étiquette du forum, renommée avec lui. Un type qu'un projet porte ne se supprime pas.

**Qui le porte :** un·e admin, choisi·e parmi celles et ceux que QuestMaster a vu·es avec le rôle admin. **Ça m'intéresse** vous ajoute à ses intéressé·es ; **Les miens** liste les projets que vous portez ou suivez.

**Les jalons** : les étapes du projet, chacune avec sa date et, si besoin, sa propre personne en charge. Cochez-les sur la page quand ils sont faits ; un jalon dépassé y est signalé.

**La validation** : **Demander une validation** poste dans le post du projet ce qu'il faut valider, en mentionnant le rôle des admins, avec trois boutons : D'accord, Pas d'accord, Sans avis. Chaque admin répond sur Discord ou sur la page, avec un commentaire facultatif sur la page, et peut changer d'avis tant qu'elle est ouverte. **À valider** liste les projets qui attendent votre réponse ; le tableau de bord les compte. La date n'est qu'un repère : la personne qui porte le projet (n'importe quel·le admin s'il n'en a pas) la clôt avec **Clore la validation…** en écrivant la conclusion, que le bot poste. Une seule validation est ouverte à la fois ; les précédentes restent sur la page avec leur conclusion.

**Les tâches liées** : « Nouvelle tâche » dans la carte du projet crée une tâche de la todo, postée dans le salon des admins avec un lien **Voir le projet**. La carte liste ces tâches avec leur état (à prendre, prise, faite) et mène à chacune.

**Les statistiques** (**Statistiques**, `/admin/projets/statistiques/`) : pour une année, les projets ouverts, terminés et abandonnés, la durée médiane des projets terminés et les jalons tenus à leur date, en tout et par type. Un projet compte l'année où il s'ouvre, et dans les terminés ou abandonnés l'année où il finit ; un jalon est tenu s'il a été coché au plus tard le jour de sa date. Aucun classement des admins.

**Les rappels** arrivent dans le post du projet, une fois par jour à l'heure réglée dans **Paramètres › Projets des admins** (10 h par défaut). Ils mentionnent la personne en charge du jalon, sinon celle du projet, sinon les intéressé·es, sinon le rôle des admins :

- un jalon, deux jours avant sa date, puis une fois le lendemain s'il est dépassé et pas coché ; changer sa date le fait rappeler de nouveau ;
- une validation, la veille de sa date, en mentionnant seulement les admins qui n'ont pas répondu ;
- un projet **en sommeil** : personne n'a écrit dans son post depuis sa période (21 jours par défaut, réglée par projet). Le bot demande s'il continue, passe en pause ou est abandonné, puis plus rien avant une autre période. Les messages du bot ne comptent pas.

Un projet **En pause** n'a aucun rappel. La page montre le dernier message lu dans le post.

**Terminer ou abandonner :** le bot l'écrit dans le post, avec le bilan ou la raison (obligatoire pour un abandon), puis archive le post sans le verrouiller. Un message dans le post le rouvre sur Discord, pas le projet : **Rouvrir** le remet en cours.

**Le forum** se règle dans **Paramètres › ID du forum des projets** ; sans lui, aucun projet ne se crée. Le bot doit pouvoir gérer les salons et les fils de ce forum.

**La visite guidée** : le bouton **Visite guidée**, en haut de **Projets**, fait le tour de la page et d'une carte de projet, des jalons aux statistiques.
