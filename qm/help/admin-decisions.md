---
title: Comment demander une décision aux admins ?
summary: Dans **Décisions**, « Demander une décision… », ou sur Discord `/decision` : le sujet, ce qui est décidé, un lien et la fin du vote. Le bot la poste dans le salon des décisions ; chaque admin vote Pour, Contre ou NSPP jusqu'à la fin.
category: Tâches des admins
audience: admin
link: /admin/decisions/
order: 20
wordings:
  - vote des admins
  - voter
  - décision
  - majorité
  - modifier une décision
  - corriger un vote
related:
  - admin-todo
  - admin-parametres
---
**Le vote** dure 3 jours par défaut (de 24 heures à 30 jours). Chaque admin vote une fois et peut changer d'avis jusqu'à la fin ; les noms sont visibles.

**Le résultat** est posté en réponse au message : « actée » si les Pour atteignent la majorité des Pour et des Contre, sinon « rejetée ». Sous le minimum de votes Pour ou Contre (3 par défaut), elle reste « sans suite » : NSPP ne compte pas.

**Les règles** se règlent dans **Paramètres › Votes des admins** : la majorité (plus de la moitié, deux tiers par défaut, trois quarts, unanimité), le minimum de votes Pour ou Contre (3 par défaut ; à 1, une seule personne peut décider) et la clôture dès que tous les admins ont voté. Chaque décision garde les règles du jour où elle a été demandée. Les validations des projets des admins suivent les mêmes règles.

**Vous seul·e**, qui l'avez demandée, pouvez clore le vote plus tôt ou l'annuler.

**Modifier une décision** : n'importe quel admin, depuis **Décisions**. Votre nom et la date s'écrivent sous le message Discord, et chaque modification reste dans l'historique de la décision (« Modifications »).

- **Vote en cours**, bouton « Modifier… » : le sujet, ce qui est décidé, le lien et la fin du vote, sans avoir à vous justifier. Les votes restent, sauf si vous cochez **Réinitialiser les votes** (dans l'encadré jaune, dès que quelqu'un a voté) : ils sont alors tous effacés et le bot demande aux admins de voter à nouveau.
- **Vote clos**, bouton « Corriger les votes… » : seuls les votes se corrigent (en changer un, en retirer un, ajouter celui d'un·e admin), et **la raison est obligatoire**, écrite sous le message. Le résultat est recompté avec les règles de la décision ; s'il change, il est annoncé à nouveau en réponse au message. Le vote d'un compte supprimé ne se modifie pas, et un vote annulé ne se corrige pas.

**Décisions** (`/admin/decisions/`) les liste toutes, avec les votes et leurs modifications. Elles ne sont jamais supprimées.
