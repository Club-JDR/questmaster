---
title: Comment donner le rôle MJ ?
summary: Sur Discord, `/role-mj membre: @…` donne le rôle MJ à un membre qui a déjà le rôle joueur·euse. Le paramètre « Rôle MJ » dit ce que la commande fait quand un membre la lance pour lui-même.
category: Membres
audience: admin
link: /admin/settings/
order: 20
wordings:
  - rôle mj
  - devenir mj
  - demande du rôle mj
  - nouveau mj
related:
  - admin-accueillir
  - admin-parametres
---
**Qui le donne :** les admins et les personnes qui ont la permission « Donner le rôle MJ ». Il faut avoir le rôle Joueur, vérifié encore au moment où le bot donne le rôle : une demande peut attendre des jours, et si la personne n'est plus joueur·euse entre-temps, elle ne le reçoit pas. Rien d'autre n'est vérifié (parties jouées, infractions, âge) : c'est votre décision. La réponse rappelle le règlement des MJ.

**Le paramètre « Rôle MJ »** (Paramètres) dit ce que `/role-mj` fait pour un membre qui le lance pour lui-même. Il ne vous concerne pas : qui peut donner le rôle le reçoit tout de suite en le lançant pour soi, quel que soit le réglage.

- **Donné par les admins seulement** (par défaut) : le bot invite le membre à vous écrire.
- **Sur demande** : une tâche « Demande du rôle MJ » arrive dans **À faire**, avec un bouton « Donner le rôle ». Pour refuser, terminez la tâche ; le bot n'écrit rien au membre, prévenez-le.
- **En libre-service** : le membre le reçoit tout de suite.

La page des commandes Discord de l'aide suit ce réglage : `/role-mj` n'y figure pour les membres que s'ils peuvent le demander ou le prendre.

Pour retirer le rôle, faites-le à la main sur Discord.
