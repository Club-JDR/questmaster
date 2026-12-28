---
title: Que règlent les paramètres ?
summary: **Paramètres** (`/admin/settings/`, admins seulement) règle l'affichage, les permissions des salons de partie, les profils Discord, l'adhésion, le rôle MJ, les votes des admins et l'heure des rappels des projets, et remplace certains identifiants Discord. À manier avec prudence.
category: Administrer QuestMaster
audience: admin
link: /admin/settings/
order: 30
wordings:
  - réglages
  - configuration
  - vider le cache
  - identifiant de salon
  - relire les salons
  - salon vide
related:
  - admin-role-mj
  - admin-permissions
---
**Les réglages du Club :**

- **Affichage** : cartes par page, sessions et annonces du tableau de bord.
- **Permissions des salons de partie** : au-delà d'un nombre de rôles sur le serveur, les joueur·euses accèdent aux salons sans rôle dédié.
- **Profils Discord** : combien de profils sont rafraîchis à chaque passage.
- **Adhésions** : la gravité d'infraction qui bloque l'adhésion, et pendant combien de mois.
- **Rôle MJ** : donné par les admins, sur demande, ou en libre-service.
- **Votes des admins** : la majorité qui adopte une décision ou la validation d'un projet, le minimum de votes Pour ou Contre (3 par défaut) et la clôture dès que tous ont voté.
- **Projets des admins** : l'heure à laquelle le bot envoie les rappels des projets dans leurs posts (10 h par défaut).

**Les identifiants Discord** (serveur, rôles, salons), l'invitation du site et le lien du règlement des MJ peuvent être remplacés ici. Les salons, forums et rôles se choisissent par leur nom ; **Autre (saisir un ID)** prend un identifiant que la liste n'a pas. La valeur en vigueur est affichée sous chaque champ, avec son nom ; choisissez « Valeur d'environnement » (ou videz le champ) pour revenir à celle du serveur. Un salon vide dit ce qu'il coupe (« Vide : /decision est refusée »). Une erreur peut casser QuestMaster : vérifiez avant d'enregistrer.

**Les noms** sont lus sur Discord toutes les heures. Un salon ou un rôle créé depuis manque ? **Relire** les relit en moins d'une minute.

**Cache** : vide une donnée gardée en mémoire (systèmes, badges, statistiques…) après une correction faite à la main.

**La visite guidée** : le bouton **Visite guidée**, en haut de **Paramètres**, passe en revue chaque section.
